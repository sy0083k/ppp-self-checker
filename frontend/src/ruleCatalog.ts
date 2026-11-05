const EXCEPTION_ENABLED_ITEMS = new Set<string>(['공유재산의 취득', '공유재산의 처분'])

export function isPropertyRelatedSourceItem(label: string): boolean {
  return EXCEPTION_ENABLED_ITEMS.has(label)
}
