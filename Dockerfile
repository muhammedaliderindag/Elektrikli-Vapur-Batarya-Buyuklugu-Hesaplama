FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd --no-create-home panel
USER panel
# __pycache__ yazilamadigi icin; matplotlib onbellegi de /tmp'ye gider
ENV PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=/tmp
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
    CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/', timeout=4)"
CMD ["uvicorn", "vapur_opt.panel:app", "--host", "0.0.0.0", "--port", "8000"]
