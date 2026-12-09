param(
    [string]$OutFile = (Join-Path (Split-Path -Parent $PSScriptRoot) 'assets\rotate-screen.ico')
)

Add-Type -AssemblyName System.Drawing

function New-RoundedRectPath([Drawing.RectangleF]$rect, [float]$radius) {
    $path = [Drawing.Drawing2D.GraphicsPath]::new()
    $d = $radius * 2
    $path.AddArc($rect.X, $rect.Y, $d, $d, 180, 90)
    $path.AddArc($rect.Right - $d, $rect.Y, $d, $d, 270, 90)
    $path.AddArc($rect.Right - $d, $rect.Bottom - $d, $d, $d, 0, 90)
    $path.AddArc($rect.X, $rect.Bottom - $d, $d, $d, 90, 90)
    $path.CloseFigure()
    return $path
}

function Get-IconDib([Drawing.Bitmap]$bmp) {
    $w = $bmp.Width
    $h = $bmp.Height
    $rect = [Drawing.Rectangle]::new(0, 0, $w, $h)
    $locked = $bmp.LockBits($rect, [Drawing.Imaging.ImageLockMode]::ReadOnly, [Drawing.Imaging.PixelFormat]::Format32bppArgb)
    $stride = $locked.Stride
    $pixels = [byte[]]::new($stride * $h)
    [Runtime.InteropServices.Marshal]::Copy($locked.Scan0, $pixels, 0, $pixels.Length)
    $bmp.UnlockBits($locked)

    $ms = [IO.MemoryStream]::new()
    $bw = [IO.BinaryWriter]::new($ms)
    $bw.Write([UInt32]40)
    $bw.Write([Int32]$w)
    $bw.Write([Int32]($h * 2))
    $bw.Write([UInt16]1)
    $bw.Write([UInt16]32)
    $bw.Write([UInt32]0)
    $bw.Write([UInt32]0)
    $bw.Write([Int32]0)
    $bw.Write([Int32]0)
    $bw.Write([UInt32]0)
    $bw.Write([UInt32]0)

    for ($y = $h - 1; $y -ge 0; $y--) {
        $bw.Write($pixels, $y * $stride, $w * 4)
    }

    $maskStride = [int]([Math]::Ceiling($w / 32.0) * 4)
    for ($y = $h - 1; $y -ge 0; $y--) {
        $row = [byte[]]::new($maskStride)
        for ($x = 0; $x -lt $w; $x++) {
            $alpha = $pixels[$y * $stride + $x * 4 + 3]
            if ($alpha -eq 0) {
                $byteIndex = [int][Math]::Floor($x / 8)
                $bit = 7 - ($x % 8)
                $row[$byteIndex] = $row[$byteIndex] -bor (1 -shl $bit)
            }
        }
        $bw.Write($row, 0, $maskStride)
    }
    $bw.Flush()
    Write-Output -NoEnumerate $ms.ToArray()
}

$sizes = @(16, 24, 32, 48, 64, 256)
$images = @()

foreach ($size in $sizes) {
    $bmp = [Drawing.Bitmap]::new([int]$size, [int]$size, [Drawing.Imaging.PixelFormat]::Format32bppArgb)
    $g = [Drawing.Graphics]::FromImage($bmp)
    $g.SmoothingMode = [Drawing.Drawing2D.SmoothingMode]::AntiAlias
    $g.Clear([Drawing.Color]::Transparent)

    $margin = [float]([Math]::Max(0.0, $size * 0.04))
    $rect = [Drawing.RectangleF]::new($margin, $margin, [float]($size - 2 * $margin), [float]($size - 2 * $margin))
    $radius = [float]([Math]::Max(1.5, $size * 0.22))
    $path = New-RoundedRectPath $rect $radius
    $brush = [Drawing.Drawing2D.LinearGradientBrush]::new(
        $rect,
        [Drawing.Color]::FromArgb(255, 37, 99, 168),
        [Drawing.Color]::FromArgb(255, 15, 52, 98),
        [Drawing.Drawing2D.LinearGradientMode]::Vertical)
    $g.FillPath($brush, $path)

    $cx = [double]($size / 2.0)
    $cy = [double]($size / 2.0)
    $rad = [double]($size * 0.285)
    $penWidth = [float]([Math]::Max(1.3, $size * 0.085))
    $pen = [Drawing.Pen]::new([Drawing.Color]::White, $penWidth)
    $pen.StartCap = [Drawing.Drawing2D.LineCap]::Round
    $pen.EndCap = [Drawing.Drawing2D.LineCap]::Round
    $arcRect = [Drawing.RectangleF]::new([float]($cx - $rad), [float]($cy - $rad), [float](2 * $rad), [float](2 * $rad))
    $startAngle = 40.0
    $sweep = 280.0
    $g.DrawArc($pen, $arcRect, [float]$startAngle, [float]$sweep)

    $endAngle = ($startAngle + $sweep) * [Math]::PI / 180.0
    $ex = $cx + $rad * [Math]::Cos($endAngle)
    $ey = $cy + $rad * [Math]::Sin($endAngle)
    $tx = -[Math]::Sin($endAngle)
    $ty = [Math]::Cos($endAngle)

    $headLen = [double]([Math]::Max(2.0, $size * 0.15))
    $headHalf = [double]([Math]::Max(1.6, $size * 0.105))
    $tip = [Drawing.PointF]::new([float]($ex + $tx * $headLen), [float]($ey + $ty * $headLen))
    $baseX = $ex - $tx * $headLen * 0.25
    $baseY = $ey - $ty * $headLen * 0.25
    $px = -$ty * $headHalf
    $py = $tx * $headHalf
    $p1 = [Drawing.PointF]::new([float]($baseX + $px), [float]($baseY + $py))
    $p2 = [Drawing.PointF]::new([float]($baseX - $px), [float]($baseY - $py))
    $white = [Drawing.SolidBrush]::new([Drawing.Color]::White)
    $g.FillPolygon($white, [Drawing.PointF[]]@($tip, $p1, $p2))

    $white.Dispose()
    $pen.Dispose()
    $brush.Dispose()
    $path.Dispose()
    $g.Dispose()

    $images += , (Get-IconDib $bmp)
    $bmp.Dispose()
}

$outDir = Split-Path -Parent $OutFile
if (-not (Test-Path -LiteralPath $outDir)) {
    New-Item -ItemType Directory -Path $outDir -Force | Out-Null
}

$fs = [IO.File]::Create($OutFile)
$writer = [IO.BinaryWriter]::new($fs)
$writer.Write([UInt16]0)
$writer.Write([UInt16]1)
$writer.Write([UInt16]$sizes.Count)
$offset = 6 + 16 * $sizes.Count
for ($i = 0; $i -lt $sizes.Count; $i++) {
    $s = $sizes[$i]
    $dim = if ($s -ge 256) { [Byte]0 } else { [Byte]$s }
    $writer.Write([Byte]$dim)
    $writer.Write([Byte]$dim)
    $writer.Write([Byte]0)
    $writer.Write([Byte]0)
    $writer.Write([UInt16]1)
    $writer.Write([UInt16]32)
    $writer.Write([UInt32]$images[$i].Length)
    $writer.Write([UInt32]$offset)
    $offset += $images[$i].Length
}
foreach ($data in $images) {
    $writer.Write($data)
}
$writer.Close()

Write-Output "Wrote $OutFile ($((Get-Item $OutFile).Length) bytes)"
