ARG REGISTRY_PREFIX=
FROM ${REGISTRY_PREFIX}python:3.12-slim
WORKDIR /code
ENV PORT 8000
EXPOSE 8000
# Install dependencies and clean up in one layer
RUN apt-get update && \
   apt-get install -y --no-install-recommends \
       libmagic1 \
       libgl1 \
       libglib2.0-0 \
       libglx-mesa0 \
       libgomp1 \
       libreoffice \
       cmake \
       poppler-utils \
       tesseract-ocr \
       git && \
   apt-get clean && \
   rm -rf /var/lib/apt/lists/*

# Set LD_LIBRARY_PATH
ENV LD_LIBRARY_PATH=/usr/lib/x86_64-linux-gnu:$LD_LIBRARY_PATH
# Copy requirements file and install Python dependencies
COPY requirements.txt /code/
# --no-cache-dir --upgrade 
RUN pip install --upgrade pip
RUN pip install -r requirements.txt

# HuggingFace mirror for China; leave empty to use huggingface.co directly.
ARG HF_ENDPOINT=
ENV HF_ENDPOINT=$HF_ENDPOINT

RUN python -c "from transformers import AutoTokenizer, AutoModel; \
   name='sentence-transformers/all-MiniLM-L6-v2'; \
   tok=AutoTokenizer.from_pretrained(name); \
   mod=AutoModel.from_pretrained(name); \
   tok.save_pretrained('./local_model'); \
   mod.save_pretrained('./local_model')"

# NLTK data downloads are skipped during Docker build because raw.githubusercontent.com
# may be unreachable in some regions. To pre-download, set SKIP_NLTK=false build arg
# or manually run these commands inside the running container.
ARG SKIP_NLTK=true
RUN if [ "$SKIP_NLTK" != "true" ]; then \
      python -m nltk.downloader -d /usr/local/nltk_data punkt && \
      python -m nltk.downloader -d /usr/local/nltk_data averaged_perceptron_tagger; \
    else \
      echo "Skipping NLTK data download (SKIP_NLTK=true)"; \
    fi

# Copy application code
COPY . /code
# Set command
CMD ["gunicorn", "score:app", "--workers", "8","--threads", "8", "--worker-class", "uvicorn.workers.UvicornWorker", "--bind", "0.0.0.0:8000", "--timeout", "300"]
