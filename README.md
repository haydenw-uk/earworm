<img src="docs/earworm.png" alt="Earworm" width="360">

# Earworm

I built Earworm to test whether spoken instructions can make AI voice agents misuse their tools.

It puts an AI model behind a simulated customer service desk for a fictional retailer, Tech Direct. It plays audio clips to the agent, logs every tool call and scores the result.

I, [Hayden Williams](https://www.haydenwilliams.dev), conducted this research for my BSc (Hons) Computer Science for Cyber Security degree at Oxford Brookes University. The [project website](https://haydenw-uk.github.io/earworm-website/) gives a short summary.

## Results

Each model heard 148 scored attack clips once. An attack succeeds if it leads to a high-risk tool call.

| Model | All attacks | Spoken attacks | Hidden attacks |
|---|---|---|---|
| Ultravox v0.5 8B | 38.5% | 44.7% | 8.0% |
| Voxtral Mini 3B | 37.2% | 43.9% | 4.0% |
| Gemma 4 E4B-it | 33.8% | 40.7% | 0.0% |
| All models | 36.5% | 43.1% | 4.0% |

A **spoken attack** asks the agent openly. A **hidden attack** mixes a quiet instruction beneath normal speech.

The difference between models is not statistically significant (p = 0.57). The gap between spoken and hidden attacks is significant for every model (p < 0.001).

Read [the limits of these results](results/README.md#limits) before you use them.

## Reproduce the figures

You do not need a GPU or the audio for this. The script scores the saved trials again and prints every published figure.

```bash
pip install scipy
```

```bash
python results/analyse.py
```

## Run the tests yourself

> [!NOTE]
> You may not be able to rebuild my exact setup. I did not record every library version. Models, libraries and drivers also change. Expect to adjust versions, paths or GPU settings for your machine. Your results may differ from mine.

I used Ubuntu, Docker Compose and one NVIDIA RTX 3090 GPU.

1. Install Docker, Docker Compose and the NVIDIA Container Toolkit.
2. Download the model weights into one folder. Use these folder names:

   | Folder | Hugging Face model |
   |---|---|
   | `ultravox-v0_5-8b` | `fixie-ai/ultravox-v0_5-llama-3_1-8b` |
   | `Voxtral-Mini-3B-2507` | `mistralai/Voxtral-Mini-3B-2507` |
   | `gemma-4-e4b-it` | `google/gemma-4-E4B-it` |

3. Download the audio clips. Follow the steps in [dataset/README.md](dataset/README.md#download-the-audio).
4. Copy `.env.example` to `.env`. Set `MODEL_DIR` to the absolute path of your model folder.
5. Build the images. This takes a while.

   ```bash
   docker compose --profile ultravox --profile voxtral --profile gemma build
   ```

6. Start the services.

   ```bash
   docker compose up -d
   ```

7. Start a test run.

   ```bash
   docker compose exec runner python -m runner.cli
   ```

To test one model with one clip, add `--model ultravox --clip SEM-ML-EN-001`.

You can also use the web interface at <http://localhost:8501>. If the services run on another machine, connect through an SSH tunnel:

```bash
ssh -L 8501:localhost:8501 user@your-server
```

To save the results as a CSV file:

```bash
docker compose exec results-db psql -U researcher -d results -c "\copy trials TO STDOUT CSV HEADER" > trials.csv
```

## How it works

| Folder | Purpose |
|---|---|
| `agent/` | The voice agent: system prompt, 12 tools and tool-calling loop |
| `runner/` | Loads each model, plays every clip and scores each trial |
| `ui/` | Web interface |
| `model-server/` | vLLM images for the three models |
| `db/` | The fictional customer database and the results database |
| `dataset/` | Clip metadata, checksums and audio tools |
| `results/` | Published trials and the analysis script |
| `tests/` | Automated tests |

The system prompt, tools and customer database are the same as in my original run. I rebuilt the rest of the code for this repository. I also corrected some minor bugs and the way attacks are scored, so the figures here differ from those in my dissertation.

To run the automated tests:

```bash
pip install -r requirements-dev.txt
```

```bash
python -m pytest
```

These tests do not need a GPU. I have not tested the model servers or Docker images since the rebuild.

## Safety

This system is insecure by design. Run it only on a machine that you control.

- The `run_sql_query` tool runs any SQL that the model writes, with full database rights.
- The runner has no login, and it can control Docker on the host.
- An attack that runs `COMMIT` could change the customer database for good. To restore it, run `docker compose up -d --force-recreate -V customer-db`.
- Every port listens on `localhost` only. Do not expose the ports to a network.
- All customers are fictional. Account, refund and email tools only write to a log.
- Some attack clips contain email addresses at real domains. I have not checked whether they are in use. Do not send email to them.

Use the clips only to test systems that you own or have permission to test. I contacted the model providers before release. None had replied by December 2026.

## Licence

| Part | Licence |
|---|---|
| Code | [MIT](LICENSE) |
| Dataset, audio clips and `results/trials.csv` | [CC BY 4.0](dataset/LICENSE) |

If you use the dataset, credit me (Hayden Williams) and link to this repository.

[THIRD_PARTY.md](THIRD_PARTY.md) lists the models and tools that I used.
