FROM nikolaik/python-nodejs:python3.10-nodejs19

# Remove problematic yarn repo + fix debian archive + install required packages
RUN rm -f /etc/apt/sources.list.d/yarn.list && \
    sed -i 's|http://deb.debian.org/debian|http://archive.debian.org/debian|g' /etc/apt/sources.list && \
    sed -i '/security.debian.org/d' /etc/apt/sources.list && \
    apt-get update && \
    apt-get install -y --no-install-recommends \
        ffmpeg \
        aria2 \
        git && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/*

COPY . /app/
WORKDIR /app/

RUN python -m pip install --no-cache-dir --upgrade pip
RUN pip install --no-cache-dir -r requirements.txt

RUN python3 -c 'import pytgcalls, pathlib; p = pathlib.Path(pytgcalls.__file__).parent / "mtproto" / "pyrogram_client.py"; txt = p.read_text(); p.write_text(txt.replace("chat_id = self.chat_id(data2[update.chat_id])", "chat_id = self.chat_id(data2[update.chat_id]) if hasattr(update, \"chat_id\") else 0"))'

CMD ["bash", "start"]
