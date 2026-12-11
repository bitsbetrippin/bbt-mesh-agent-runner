FROM python@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 MPLCONFIGDIR=/tmp/matplotlib HOME=/tmp
# The qualified image ID and complete dpkg inventory accompany each receipt.
RUN apt-get update && apt-get install -y --no-install-recommends libreoffice-writer poppler-utils fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
COPY requirements.lock /opt/requirements.lock
RUN pip install --no-cache-dir -r /opt/requirements.lock && pip check && dpkg-query -W > /opt/system-packages.tsv
USER 65534:65534
WORKDIR /workspace
ENTRYPOINT ["python", "-I", "-B"]
