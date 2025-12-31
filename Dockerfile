FROM python:3.10-slim

#设置环境变量
ENV PYTHONDONTWRITEBYTECODE=1

#确保控制台输出及时显示
ENV PYTHONUNBUFFERED=1

#设置工作目录
WORKDIR /app
#安装依赖
COPY requirements.txt /app/

RUN pip install --upgrade pip && \
    pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

COPY . /app/

EXPOSE 8000

CMD ["python","managy.py"]