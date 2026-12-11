"""CLI: python -m benchmarks"""

from pathlib import Path

from benchmarks.fixtures import large_dense_endpoint, moe_endpoint, small_dense_endpoint
from benchmarks.report import write_reports
from benchmarks.runner import BenchmarkRunner


def main() -> None:
    runner = BenchmarkRunner()
    result = runner.run_suite(
        [small_dense_endpoint(), large_dense_endpoint(), moe_endpoint()],
        live_verified=False,
        notes=["CLI default uses synthetic fixtures only."],
    )
    out = Path(__file__).resolve().parent / "output"
    json_path, md_path = write_reports(result, out)
    print(f"Wrote {json_path}")
    print(f"Wrote {md_path}")
    for model_id, stats in sorted(result.summary.items()):
        print(
            f"{model_id}: score={stats['mean_score']:.3f} "
            f"success={stats['success_rate']:.3f}"
        )


if __name__ == "__main__":
    main()
