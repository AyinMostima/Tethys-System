/**
 * Path Utilities for Tethys Desktop
 * 
 * Provides consistent path handling across the application.
 * All paths are normalized to use forward slashes for API calls
 * and can be converted to Windows-style backslashes for display.
 */

/**
 * Normalize path to use forward slashes (Unix style).
 * This is the standard format for API calls and internal storage.
 */
export function normalizePath(path: string): string {
  if (!path) return ''
  return path.replace(/\\/g, '/')
}

/**
 * Convert path to Windows-style backslashes for display.
 */
export function toWindowsPath(path: string): string {
  if (!path) return ''
  return path.replace(/\//g, '\\')
}

/**
 * Join path segments using forward slashes.
 * Removes trailing/leading slashes from segments before joining.
 */
export function joinPath(...parts: string[]): string {
  return parts
    .map(p => p.replace(/[/\\]+$/, '').replace(/^[/\\]+/, ''))
    .filter(p => p.length > 0)
    .join('/')
}

/**
 * Check if path is absolute (Windows or Unix style).
 */
export function isAbsolutePath(path: string): boolean {
  if (!path) return false
  // Windows: C:\... or D:\... or C:/...
  if (/^[A-Za-z]:/.test(path)) return true
  // Unix: /...
  if (path.startsWith('/')) return true
  return false
}

/**
 * Get the relative output directory path for a site.
 * 
 * IMPORTANT: This returns a RELATIVE path. The backend resolves it to absolute.
 * 
 * @param siteOutputDir - The site's output_dir (may be relative or undefined)
 * @param siteId - The site ID (used for fallback path)
 * @returns Relative path string (e.g., "sites/{siteId}/outputs")
 */
export function getSiteOutputDir(
  siteOutputDir: string | undefined,
  siteId: string
): string {
  if (siteOutputDir) {
    // If absolute, strip any drive letter for relative use (edge case handling)
    if (isAbsolutePath(siteOutputDir)) {
      // Return as-is for now - backend will handle it
      return normalizePath(siteOutputDir)
    }
    return normalizePath(siteOutputDir)
  }
  
  // Fallback: generate relative path based on site ID
  return `sites/${siteId}/outputs`
}

/**
 * Get the relative audio directory path for a site.
 * 
 * IMPORTANT: This returns the path as-is. The backend resolves relative paths.
 * 
 * @param siteAudioDir - The site's audio_dir
 * @param projectAudioDir - The project's audio_dir (fallback)
 * @returns Path string (may be relative or absolute - backend handles resolution)
 */
export function getSiteAudioDir(
  siteAudioDir: string | undefined,
  projectAudioDir: string | undefined
): string {
  if (siteAudioDir) {
    return normalizePath(siteAudioDir)
  }
  if (projectAudioDir) {
    return normalizePath(projectAudioDir)
  }
  return ''
}

/**
 * @deprecated Use getSiteOutputDir instead. Backend now resolves paths.
 * 
 * Resolve site output directory path to absolute.
 * Kept for backward compatibility - will be removed in future.
 */
export function resolveSiteOutputDir(
  siteOutputDir: string | undefined,
  siteId: string,
  projectDir: string
): string {
  const normalizedProjectDir = normalizePath(projectDir)
  
  if (siteOutputDir) {
    if (isAbsolutePath(siteOutputDir)) {
      return normalizePath(siteOutputDir)
    }
    return joinPath(normalizedProjectDir, siteOutputDir)
  }
  
  return joinPath(normalizedProjectDir, 'sites', siteId, 'outputs')
}

/**
 * @deprecated Use getSiteAudioDir instead. Backend now resolves paths.
 * 
 * Resolve site audio directory path.
 * Kept for backward compatibility - will be removed in future.
 */
export function resolveSiteAudioDir(
  siteAudioDir: string | undefined,
  projectAudioDir: string | undefined,
  projectDir: string
): string {
  if (siteAudioDir) {
    return normalizePath(siteAudioDir)
  }
  if (projectAudioDir) {
    return normalizePath(projectAudioDir)
  }
  return normalizePath(projectDir)
}

/**
 * Format path for display (truncate if too long).
 * 
 * @param path - The path to format
 * @param maxLength - Maximum display length (default 50)
 */
export function formatPathDisplay(path: string, maxLength = 50): string {
  if (!path) return '(not set)'
  
  const normalized = toWindowsPath(path) // Display in Windows style
  
  if (normalized.length <= maxLength) {
    return normalized
  }
  
  // Truncate with ellipsis in the middle
  const start = normalized.substring(0, 20)
  const end = normalized.substring(normalized.length - 25)
  return `${start}...${end}`
}
