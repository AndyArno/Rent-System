/**
 * Client-side Canvas image orientation correction and compression.
 * Spec: max long edge 1800px, JPEG quality 0.85, target <= 800 KB per image (min quality 0.65 to preserve small handwriting).
 */

const MAX_EDGE = 1800
const INITIAL_QUALITY = 0.85
const TARGET_MAX_BYTES = 800 * 1024

function canvasToBlob(canvas, quality) {
  return new Promise((resolve, reject) => {
    canvas.toBlob(
      (blob) => {
        if (blob) resolve(blob)
        else reject(new Error('Canvas 压缩失败'))
      },
      'image/jpeg',
      quality
    )
  })
}

async function loadImageSource(file) {
  if (typeof createImageBitmap === 'function') {
    try {
      return await createImageBitmap(file, { imageOrientation: 'from-image' })
    } catch {
      // Fallback to HTMLImageElement
    }
  }
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file)
    const img = new Image()
    img.onload = () => {
      URL.revokeObjectURL(url)
      resolve(img)
    }
    img.onerror = (err) => {
      URL.revokeObjectURL(url)
      reject(err)
    }
    img.src = url
  })
}

export async function compressNotebookImage(file) {
  const source = await loadImageSource(file)
  const srcW = source.width
  const srcH = source.height
  const scale = Math.min(1, MAX_EDGE / Math.max(srcW, srcH))
  const dstW = Math.max(1, Math.round(srcW * scale))
  const dstH = Math.max(1, Math.round(srcH * scale))

  const canvas = document.createElement('canvas')
  canvas.width = dstW
  canvas.height = dstH
  const ctx = canvas.getContext('2d')
  ctx.fillStyle = '#FFFFFF'
  ctx.fillRect(0, 0, dstW, dstH)
  ctx.drawImage(source, 0, 0, dstW, dstH)
  if (typeof source.close === 'function') {
    source.close()
  }

  let quality = INITIAL_QUALITY
  let blob = await canvasToBlob(canvas, quality)
  while (blob.size > TARGET_MAX_BYTES && quality > 0.66) {
    quality = Math.max(0.65, Number((quality - 0.05).toFixed(2)))
    blob = await canvasToBlob(canvas, quality)
  }

  const baseName = (file.name || 'notebook').replace(/\.[^.]+$/, '')
  const compressedFile = new File([blob], `${baseName}.jpg`, { type: 'image/jpeg' })
  return {
    file: compressedFile,
    previewUrl: URL.createObjectURL(compressedFile),
    width: dstW,
    height: dstH,
    sizeBytes: compressedFile.size,
  }
}
