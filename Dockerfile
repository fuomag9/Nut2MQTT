FROM python:3.13-slim

# Set working directory
WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application files
COPY nut2mqtt.py .

# Create volume mount point for config
VOLUME ["/config"]

# Set environment variables
ENV PYTHONUNBUFFERED=1

# Run the application
CMD ["python", "nut2mqtt.py", "/config/config.yaml"]
