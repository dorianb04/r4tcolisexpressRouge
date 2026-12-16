"use strict";
// Pure parser of a scanned or typed parcel code, also loaded by the Node unit test.
// Returns a canonical parcel reference from the allowlist, or null. Nothing else leaves it.
const parseParcelCode = (() => {
  const demonstrator = /^[A-Za-z]{2,12}-[0-9]{3,6}$/;
  const tracking = /^[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}$/;
  const reference = value => demonstrator.test(value) || tracking.test(value) ? value.toUpperCase() : null;
  return raw => {
    if (typeof raw !== "string" || raw.length > 512) return null;
    const text = raw.trim();
    if (!text || /[\s\u0000-\u001f\u007f-\u009f]/.test(text)) return null;
    const direct = reference(text);
    if (direct || !/^https?:\/\//i.test(text)) return direct;
    let url;
    try { url = new URL(text); } catch { return null; }
    if (url.username || url.password) return null;
    const found = new Set();
    try {
      for (const segment of url.pathname.split("/")) {
        const value = reference(decodeURIComponent(segment));
        if (value) found.add(value);
      }
    } catch { return null; }
    for (const value of url.searchParams.values()) {
      const id = reference(value);
      if (id) found.add(id);
    }
    return found.size === 1 ? [...found][0] : null;
  };
})();
if (typeof module === "object" && module.exports) module.exports = { parseParcelCode };
