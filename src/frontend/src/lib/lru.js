/**
 * 极简 LRU：Map 的插入顺序天然就是访问顺序。
 * 命中时先删再插，保证最近使用的排在最后。
 */
export class LRU {
  constructor(maxEntries = 3) {
    this.maxEntries = maxEntries;
    this.map = new Map();
  }

  has(key) {
    return this.map.has(key);
  }

  get(key) {
    if (!this.map.has(key)) return undefined;
    const value = this.map.get(key);
    this.map.delete(key);
    this.map.set(key, value);
    return value;
  }

  set(key, value) {
    if (this.map.has(key)) this.map.delete(key);
    this.map.set(key, value);
    while (this.map.size > this.maxEntries) {
      const oldest = this.map.keys().next().value;
      this.map.delete(oldest);
    }
  }

  get size() {
    return this.map.size;
  }

  get bytes() {
    let total = 0;
    for (const value of this.map.values()) {
      total += value?.blob?.size ?? 0;
    }
    return total;
  }
}
