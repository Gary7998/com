param(
    [string]$PdfDir = "data/manuals",
    [string]$ImageDir = "data/images",
    [string]$OutputDir = "data/processed",
    [switch]$SkipIndex
)

$argsList = @("run_build_kb.py", "--pdf_dir", $PdfDir, "--image_dir", $ImageDir, "--output_dir", $OutputDir)
if ($SkipIndex) {
    $argsList += "--skip_index"
}
python @argsList

