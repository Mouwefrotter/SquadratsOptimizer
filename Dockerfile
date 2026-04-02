# Use a lightweight Python image
FROM python:3.11-slim

# Install system dependencies for OR-Tools
RUN apt-get update && apt-get install -y \
    libcap-dev \
    && rm -rf /var/lib/apt/lists/*

# Set the working directory
WORKDIR /app

# Copy your requirements and install them
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy your script
COPY squadrat_tool.py .

# Create a volume for the CSV input and GPX output
VOLUME ["/data"]

# Run the script when the container starts
ENTRYPOINT ["python", "squadrat_tool.py"]