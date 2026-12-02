import { useCallback, useEffect, useRef, useState } from "react";

import { api } from "../api";

/** Feed 无限加载：游标由服务端下发，追加时按 id 去重。 */
export function useFeed(limit = 5) {
  const [items, setItems] = useState([]);
  const [cursor, setCursor] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const cursorRef = useRef(null);
  const loadingRef = useRef(false);
  const startedRef = useRef(false);

  const loadMore = useCallback(async () => {
    if (loadingRef.current) return;
    loadingRef.current = true;
    setLoading(true);
    setError("");

    try {
      const page = await api.getFeed({ cursor: cursorRef.current, limit });
      setItems((prev) => {
        const seen = new Set(prev.map((item) => item.id));
        return [...prev, ...page.items.filter((item) => !seen.has(item.id))];
      });
      cursorRef.current = page.next_cursor;
      setCursor(page.next_cursor);
    } catch (err) {
      setError(err.message);
    } finally {
      loadingRef.current = false;
      setLoading(false);
    }
  }, [limit]);

  useEffect(() => {
    if (startedRef.current) return;
    startedRef.current = true;
    loadMore();
  }, [loadMore]);

  return {
    items,
    loadMore,
    loading,
    error,
    hasMore: Boolean(cursor),
  };
}
