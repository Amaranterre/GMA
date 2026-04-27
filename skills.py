import json
import logging
import subprocess
from datetime import datetime, timedelta, timezone

import database

log = logging.getLogger(__name__)

_BJT = timezone(timedelta(hours=8))


def skill_lock(
    host: str,
    gpu_ids: list[int],
    duration_minutes: int,
    user_id: str,
    user_name: str,
) -> str:
    successes = []
    conflicts = []
    expires_at = None
    for gid in gpu_ids:
        result = database.lock_gpu(host, gid, user_id, user_name, duration_minutes)
        if result["success"]:
            successes.append(gid)
            expires_at = result["expires_at"]
        else:
            conflicts.append({"gpu_id": gid, **result.get("conflict", {})})
    return json.dumps(
        {
            "host": host,
            "success": successes,
            "conflicts": conflicts,
            "duration_minutes": duration_minutes,
            "expires_at": expires_at,
        },
        ensure_ascii=False,
    )


def skill_unlock(host: str, gpu_ids: list[int], user_id: str) -> str:
    results = []
    for gid in gpu_ids:
        result = database.unlock_gpu(host, gid, user_id)
        results.append({"gpu_id": gid, **result})
    return json.dumps({"host": host, "results": results}, ensure_ascii=False)


def skill_status(host: str) -> str:
    locks = database.get_host_status(host)
    lock_map = {item["gpu_id"]: item for item in locks}
    gpu_infos = _run_nvidia_smi()

    now = datetime.now(_BJT)
    output = []
    for gpu in gpu_infos:
        gid = gpu["index"]
        entry: dict = {
            "gpu_id": gid,
            "memory_used": gpu["memory_used"],
            "memory_total": gpu["memory_total"],
            "utilization": gpu["utilization"],
            "processes": gpu.get("processes", []),
            "lock": None,
        }
        if gid in lock_map:
            lk = lock_map[gid]
            exp = datetime.strptime(lk["expires_at"], "%Y-%m-%d %H:%M:%S").replace(
                tzinfo=_BJT
            )
            remaining = max(0, int((exp - now).total_seconds() / 60))
            entry["lock"] = {
                "user_id": lk["user_id"],
                "user_name": lk["user_name"],
                "expires_at": lk["expires_at"],
                "remaining_minutes": remaining,
            }
        output.append(entry)
    return json.dumps(output, ensure_ascii=False)


def _run_nvidia_smi() -> list[dict]:
    try:
        gpu_stats = _query_gpu_stats()
        uuid_map = _query_uuid_map()
        processes = _query_processes(uuid_map)
        for gpu in gpu_stats:
            gpu["processes"] = processes.get(gpu["index"], [])
        return gpu_stats
    except Exception:
        log.exception("nvidia-smi 执行失败")
        return []


def _query_gpu_stats() -> list[dict]:
    result = subprocess.run(
        [
            "nvidia-smi",
            "--query-gpu=index,memory.used,memory.total,utilization.gpu",
            "--format=csv,noheader,nounits",
        ],
        capture_output=True,
        text=True,
        timeout=10,
    )
    gpus = []
    for line in result.stdout.strip().splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 4:
            gpus.append(
                {
                    "index": int(parts[0]),
                    "memory_used": int(parts[1]),
                    "memory_total": int(parts[2]),
                    "utilization": int(parts[3]),
                }
            )
    return gpus


def _query_uuid_map() -> dict[str, int]:
    result = subprocess.run(
        ["nvidia-smi", "--query-gpu=index,uuid", "--format=csv,noheader"],
        capture_output=True,
        text=True,
        timeout=10,
    )
    mapping = {}
    for line in result.stdout.strip().splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 2:
            mapping[parts[1]] = int(parts[0])
    return mapping


def _query_processes(uuid_map: dict[str, int]) -> dict[int, list[dict]]:
    result = subprocess.run(
        [
            "nvidia-smi",
            "--query-compute-apps=gpu_uuid,pid,used_gpu_memory",
            "--format=csv,noheader,nounits",
        ],
        capture_output=True,
        text=True,
        timeout=10,
    )
    procs: dict[int, list[dict]] = {}
    for line in result.stdout.strip().splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 3:
            gpu_uuid = parts[0]
            gpu_idx = uuid_map.get(gpu_uuid)
            if gpu_idx is not None:
                procs.setdefault(gpu_idx, []).append(
                    {"pid": int(parts[1]), "memory_mb": int(parts[2])}
                )
    return procs
