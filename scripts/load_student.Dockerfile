# Ollama plus the script that downloads the student. The script is copied in because Coolify
# does not keep the repo's files next to the running containers.
FROM ollama/ollama:0.40.19
COPY scripts/load_student.sh /load_student.sh
ENTRYPOINT ["bash", "/load_student.sh"]
