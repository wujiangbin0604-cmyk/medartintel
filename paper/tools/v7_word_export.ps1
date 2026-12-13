param([Parameter(Mandatory=$true)][string]$InputDocx,[Parameter(Mandatory=$true)][string]$OutputPdf)
$ErrorActionPreference='Stop'
$word=$null
$document=$null
try {
    $word=New-Object -ComObject Word.Application
    $word.Visible=$false
    $word.DisplayAlerts=0
    $document=$word.Documents.Open($InputDocx,$false,$true)
    $document.Repaginate()
    $document.ExportAsFixedFormat($OutputPdf,17)
    Write-Output ('pages='+$document.ComputeStatistics(2))
} finally {
    if ($document) { $document.Saved=$true; $document.Close(0) }
    if ($word) { $word.NormalTemplate.Saved=$true; $word.Quit(0) }
}
