#!/bin/bash

OLLAMA_HOST="0.0.0.0:20024" nohup ollama serve > ~/bge-m3.log 2>&1 &
echo "BGE-M3 服务已启动（端口20024）"

