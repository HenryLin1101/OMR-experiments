# Hugging Face 存取

OpenScore-Lieder 目前為 gated dataset。先在 https://huggingface.co/datasets/guangyangmusic/OpenScore-Lieder 使用自己的帳號申請／接受條件，等待核准，再讓 kai 使用同一個帳號登入。

```bash
ssh kai
/home/allegro/legato/.venv/bin/huggingface-cli login
/home/allegro/legato/.venv/bin/huggingface-cli whoami
```

Token 只輸入 Hugging Face 的登入提示，不貼聊天、不放 config、不提交 Git。新主環境可用 `.venv/bin/hf auth whoami` 查看同一個使用者的快取登入；不要在實驗框架中印出 token。

申請完成不等於已核准。若仍回 DatasetNotFoundError / gated access，先檢查帳號及核准狀態，不要改用不同鏡像繞過權限。
