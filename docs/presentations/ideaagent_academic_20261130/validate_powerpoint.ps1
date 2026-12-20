param(
  [Parameter(Mandatory = $true)][string]$InputPptx,
  [Parameter(Mandatory = $true)][string]$ValidationRoot
)

$ErrorActionPreference = 'Stop'
$renderDir = Join-Path $ValidationRoot 'powerpoint-render'
$pdfPath = Join-Path $ValidationRoot 'powerpoint-render.pdf'
New-Item -ItemType Directory -Force -Path $renderDir | Out-Null

$powerPoint = $null
$presentation = $null
try {
  $powerPoint = New-Object -ComObject PowerPoint.Application
  $powerPoint.Visible = -1
  $presentation = $powerPoint.Presentations.Open($InputPptx, -1, 0, 0)
  $slideCount = $presentation.Slides.Count
  $width = [double]$presentation.PageSetup.SlideWidth
  $height = [double]$presentation.PageSetup.SlideHeight
  $shapeCounts = @()
  foreach ($slide in $presentation.Slides) {
    $shapeCounts += [pscustomobject]@{
      slide = [int]$slide.SlideIndex
      shapes = [int]$slide.Shapes.Count
    }
  }
  $presentation.Export($renderDir, 'PNG', 1920, 1080)
  $presentation.SaveAs($pdfPath, 32)
  $summary = [pscustomobject]@{
    application = 'Microsoft PowerPoint'
    version = [string]$powerPoint.Version
    slides = $slideCount
    slide_width_points = $width
    slide_height_points = $height
    rendered_pngs = (Get-ChildItem -LiteralPath $renderDir -Filter '*.PNG').Count
    pdf_bytes = (Get-Item -LiteralPath $pdfPath).Length
    shape_counts = $shapeCounts
  }
  $summary | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $ValidationRoot 'powerpoint-validation.json') -Encoding UTF8
  $summary | ConvertTo-Json -Depth 4
}
finally {
  if ($presentation -ne $null) { $presentation.Close() }
  if ($powerPoint -ne $null) { $powerPoint.Quit() }
  if ($presentation -ne $null) { [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($presentation) }
  if ($powerPoint -ne $null) { [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($powerPoint) }
  [GC]::Collect()
  [GC]::WaitForPendingFinalizers()
}
