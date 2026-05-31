param(
    [Parameter(Mandatory = $true)][string]$InputCsv,
    [string]$OutputCsv = "submission.csv",
    [string]$LogDir = "data/processed/eval_logs"
)

python run_batch.py --input $InputCsv --output $OutputCsv --log_dir $LogDir

