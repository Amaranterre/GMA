FROM harbor.xaminim.com/minimax-pub/python3.13-slim:latest

WORKDIR /app

ENV proxy="http://pac-internal.xaminim.com:3129"
ENV https_proxy=$proxy
ENV http_proxy=$proxy
ENV ftp_proxy=$proxy
ENV no_proxy="localhost,127.0.0.1,*.xaminim.com,thirdpart-proxy-prod.xaminim.com,10.0.0.0/8,*.myqcloud.com"

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

CMD ["python", "main.py"]
