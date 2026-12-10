# SmartRenameAI Lite — balanced filename update

This patch updates the existing modular project to use the **balanced** filename style.

## What changes

- Targets 2–4 meaningful words per filename (extension excluded).
- Removes filler/connective words such as `with`, `the`, `in`, and `and`.
- Removes generic labels such as `file`, `document`, `script`, and `screenshot`.
- Preserves useful subject, topic, algorithm, tool, and error terms.
- Uses the AI shortening pass before the deterministic 4-word safety cap.
- Updates the summary prompt to ask the model to express uncertainty instead of guessing.

## Apply

Extract this ZIP into `F:\SmartRenameAI-Lite` and allow it to overwrite the three matching files:

- `config.py`
- `intelligence\filename_generator.py`
- `intelligence\validator.py`

This is a source-code patch; it does not change file operations, database behavior, or the approval workflow.

## Test

```powershell
python main.py test_docs --model qwen2.5vl:3b --vision-model qwen2.5vl:3b
```

Review the suggestions manually. This patch does not rename or move files.
