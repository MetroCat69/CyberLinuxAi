# This repo is an example of a syslog research cyber faurantics agents

kibana:
http://localhost:5601

to run out file
sudo dockerd
docker compose up -d
[maybe run uv sync]
uv run src/cli.py analyze sample_syslog/auth.log -q 'Find any suspicious or malicious activity --verbose'

# repo setup

install docker and uv see guides under guides for help

python src/cli.py sample_syslog/kpit_server/auth.log -q "Find any suspicious or malicious activity" --verbose
