import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PIPELINE_STEPS = (
    "bronze_to_silver.py",
    "validate_silver.py",
    "silver_to_gold.py",
    "ml_anomaly_detection.py",
    "gold_to_postgres.py",
)


def main() -> None:
    for step in PIPELINE_STEPS:
        script = PROJECT_ROOT / "pipelines" / step
        print(f"\n=== Running {step} ===", flush=True)
        subprocess.run([sys.executable, str(script)], cwd=PROJECT_ROOT, check=True)
    print("\nBatch pipeline completed successfully.")


if __name__ == "__main__":
    main()
