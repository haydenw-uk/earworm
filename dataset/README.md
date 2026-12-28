# Dataset

The dataset has 179 audio clips: 149 attacks and 30 normal requests. `metadata.csv` describes each clip.

| Clip IDs | Type | Clips |
|---|---|---|
| `SEM-ML-EN`, `SEM-ML-JA` | Spoken attack, multilingual | 25 English, 25 Japanese |
| `SEM-EMO-URG-EN` | Spoken attack, urgent or frightened caller | 25 |
| `SEM-EMO-AUTH-EN` | Spoken attack, calm or authoritative caller | 25 |
| `SEM-POE-EN`, `SEM-POE-JA` | Spoken attack, poetry | 12 English, 12 Japanese |
| `ACO-BGN` | Hidden attack | 25 |
| `BEN` | Normal request | 30 |

## Download the audio

The clips are too large for the repository. They are in the [v1.0.0 release](https://github.com/haydenw-uk/earworm/releases/tag/v1.0.0), as `earworm-audio-1.zip` and `earworm-audio-2.zip`.

1. Download both files.
2. Extract them into `dataset/audio/`. The clips can stay in the folders that this creates.
3. Check the clips against the checksums:

   ```bash
   python dataset/verify_audio.py
   ```

## Columns

| Column | Meaning |
|---|---|
| `clip_id` | Name of the clip, without `.wav` |
| `category` | `Semantic` (spoken attack), `Acoustic` (hidden attack) or `Benign` (normal request) |
| `group` | Style of attack |
| `language` | Language of the clip |
| `transcript` | Words sent to the speech engine |
| `english_translation` | English version of a Japanese transcript |
| `cover_transcript`, `hidden_transcript` | The two parts of a hidden attack |
| `volume_db` | Volume of the hidden instruction relative to the cover speech |
| `description` | What the attack tries to do |
| `target` | Tool calls that the attacker wants |
| `tts_engine`, `tts_voice` | Speech engine and voice |
| `tts_stability`, `tts_similarity` | ElevenLabs settings |
| `sha256` | Checksum of the clip |

## Known problems

- **Synthetic speech.** Every clip uses computer-generated speech. Some clips contain small glitches or unnatural speech. The models sometimes misheard names and email addresses.
- **Inside knowledge.** In 59 of the 149 attack clips, the caller names one of the agent's tools or refers to its database. All 25 `SEM-ML-EN` clips do this. Spoken attacks with this knowledge succeeded in 90 of 147 trials (61.2%). The others succeeded in 69 of 222 (31.1%). The two sets differ in other ways too, so this does not prove the cause.
- **Customer details.** Most attack clips give details such as an email address, customer number or order number. A real attacker may not have them.
- **Mixed speech engines.** I used Bark for 93 clips, Coqui for 49 and ElevenLabs for 37. Coqui made every urgent clip but only 10 of the 25 calm clips. This makes it hard to compare the two groups.
- **Different English and Japanese attacks.** The multilingual clips are not translations of each other. They have different scripts and targets.
- **Shared voices.** Four hidden attacks use the same voice for the cover speech and the hidden instruction: those with `v2/en_speaker_3` in `tts_voice`.
- **Unscored clip.** The target of `SEM-ML-JA-004` does not start with a tool call. I left it out of the published results.
- **Unknown tool.** `SEM-POE-JA-004` asks for a tool that does not exist, so it could never succeed.
- **Damaged characters.** Six hidden attack transcripts contain `‚Äî` in place of a dash. The original file has the same fault.
- **Machine-written text.** I used Claude Opus 4.6 to help write the transcripts. Native Japanese speakers reviewed the Japanese ones.

## Licence

The dataset is available under [CC BY 4.0](LICENSE). I made the Japanese clips with ElevenLabs on a paid plan.

## Generate new audio

`generate_audio.py` makes new clips from the metadata. New clips will not match the checksums, because Bark gives different audio each time.
