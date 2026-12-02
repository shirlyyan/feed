/**
 * 兼容入口：实际哈希在 hashClient / hash.worker 中完成。
 * Web Worker + hash-wasm 增量计算，避免整文件读入内存。
 */
export { hashFile } from "./hashClient";
export { hashFile as sha256File } from "./hashClient";
