param([Parameter(Mandatory=$true)][string]$InputDocx,[Parameter(Mandatory=$true)][string]$OutputJson)
$ErrorActionPreference='Stop'
$word=$null;$doc=$null
try {
 $word=New-Object -ComObject Word.Application;$word.Visible=$false;$word.DisplayAlerts=0
 $doc=$word.Documents.Open($InputDocx,$false,$true);$doc.Repaginate()
 $tables=@();$index=0
 foreach($table in $doc.Tables){
  $index++;$start=$table.Range.Duplicate;$start.Collapse(1);$end=$table.Range.Duplicate;$end.Collapse(0)
  $tables+=@{index=$index;start_physical_page=$start.Information(3);end_physical_page=$end.Information(3);start_printed_page=$start.Information(1);end_printed_page=$end.Information(1);rows=$table.Rows.Count;columns=$table.Columns.Count}
 }
 $report=@{pages=$doc.ComputeStatistics(2);tables=$tables;toc_count=$doc.TablesOfContents.Count;sections=$doc.Sections.Count;native_word_version=$word.Version;inspection='Read-only Microsoft Word pagination; no saved edits'}
 $report | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $OutputJson -Encoding UTF8
 Write-Output ($report | ConvertTo-Json -Depth 8 -Compress)
} finally {
 if($doc){$doc.Saved=$true;$doc.Close(0)}
 if($word){$word.NormalTemplate.Saved=$true;$word.Quit(0)}
}
