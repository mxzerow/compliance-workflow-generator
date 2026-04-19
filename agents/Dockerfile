FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
# Install CPU-only PyTorch FIRST so that sentence-transformers reuses this
# build and does not pull in 2 GB of CUDA packages (the default torch wheel).
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu
RUN pip install --no-cache-dir -r requirements.txt
# Pre-download the embedding model so containers start without outbound network access
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')"
COPY . ./agents/
EXPOSE 8000
CMD ["uvicorn", "agents.main:app", "--host", "0.0.0.0", "--port", "8000"]
