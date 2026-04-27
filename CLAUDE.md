# Overview

你需要使用一个基于飞书机器人API实现的线上飞书机器人用来管理一个集群当中的GPU资源使用。每个用户通过在飞书群组中向飞书机器人申请占用GPU资源某些时间（lock操作），飞书机器人则会判断这个资源是否已经被其他用户占用，并根据不同情况回复。


# Implementation

## 飞书server端

基于长连接接受事件。飞书侧的权限以及密钥已经配置好，你只需要提供环境变量配置用来传输信息。

关于具体的代码开发，参考飞书的文档

## 主逻辑实现

消息通过基于Openai API的agent实现

通过小型数据库如 Sqlite来记录哪些时段GPU资源已经被占用。

将操作抽象为三种：lock, unlock, status，分别是占用，解锁以及查询集群占用信息（附带nvidia-smi）。你应该将这些包装为静态的Skill提供给agent，避免注入等问题。简而言之，你要保证这三个操作只可能涉及数据库的操作和一个`nvidia-smi`的bash指令

# Examples

## Lock

Person:
```
@GMA lock h100-1 GPU 6,7 30min
```

Bot:
```
已在 **h100-1** 上为你锁定 **GPU 6、7**，时长 **30 分钟（30m）**。  
到期会自动释放；如需提前释放可发：`unlock h100-1 6,7`。
```

## Status

Person:
```
@GMA h100-1 status
```

Bot:
```
ih100-1 状态如下（含锁定状态 + 实际占用）：

- GPU0：**未锁定**｜显存 **2081/81559 MB**｜利用率 **0%**｜进程 **2**（pid 641835 1544MB；pid 642118 520MB）
- GPU1：**已锁定（你）**｜剩余 **59m**（到期 16:05）｜显存 **1553/81559 MB**｜利用率 **0%**｜进程 **1**（pid 642118 1544MB）
- GPU2：**未锁定**｜显存 **4/81559 MB**｜利用率 **0%**｜进程 0
- GPU3：**未锁定**｜显存 **4/81559 MB**｜利用率 **0%**｜进程 0
- GPU4：**未锁定**｜显存 **4/81559 MB**｜利用率 **0%**｜进程 0
- GPU5：**未锁定**｜显存 **4/81559 MB**｜利用率 **0%**｜进程 0
- GPU6：**未锁定**｜显存 **4/81559 MB**｜利用率 **0%**｜进程 0
- GPU7：**未锁定**｜显存 **4/81559 MB**｜利用率 **0%**｜进程 0
```

# Tricky Gatcha

- 服务端从飞书接受消息时，要注意对请求进行去重。相同内容的请求可能会多次被推送给代码，但你只能回复一次而不是多次回复


# 如何开发：
在harbor.xaminim.com/minimax-pub/python3.13-slim:latest这个镜像上开发。

代理：

```
export proxy="http://pac-internal.xaminim.com:3129" && export https_proxy=$proxy && export http_proxy=$proxy && export ftp_proxy=$proxy && export no_proxy="localhost,127.0.0.1,*.xaminim.com,thirdpart-proxy-prod.xaminim.com,10.0.0.0/8,*.myqcloud.com"
```

ubuntu镜像：
```
https://mirrors.tuna.tsinghua.edu.cn/help/ubuntu/
```

**严禁在宿主机上项目地址外进行任何操作**。开发仅限于镜像
