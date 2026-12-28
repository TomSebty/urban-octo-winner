FROM python:3.11-slim

WORKDIR /app

RUN pip install --no-cache-dir uv

# requirements.txt starts with "-e ." (the local package). Hatchling needs README.md
# and app/ to build that, so install third-party deps first and copy the source after.
COPY requirements.txt .
RUN sed '/^-e /d' requirements.txt > /tmp/req.txt \
    && uv pip install --system -r /tmp/req.txt

COPY . .
RUN sed -i 's/\r$//' docker-entrypoint.sh && chmod +x docker-entrypoint.sh

EXPOSE 8000
ENTRYPOINT ["./docker-entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
