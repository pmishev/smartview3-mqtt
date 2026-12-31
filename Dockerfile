FROM python:3.13-alpine

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY main.py publisher.py readings.py sensors.py decoder.py recorder.py ./

ENV PYTHONUNBUFFERED=1

CMD ["python", "main.py"]
