FROM python:3.14-slim
WORKDIR /app
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY .streamlit .streamlit
COPY dashboard.py .
COPY scripts scripts
COPY sql sql
COPY src src
