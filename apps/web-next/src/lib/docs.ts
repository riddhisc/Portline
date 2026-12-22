/**
 * Reads which documents are on file for each shipment from the same browser database the current
 * Portline app writes to ("portline-docs"). Read only: uploading documents arrives with the next stage.
 */
export function loadDocKinds(): Promise<Record<string, string[]>> {
  return new Promise((resolve) => {
    try {
      const open = indexedDB.open("portline-docs");
      open.onerror = () => resolve({});
      open.onsuccess = () => {
        const db = open.result;
        if (!db.objectStoreNames.contains("d")) {
          db.close();
          resolve({});
          return;
        }
        const req = db.transaction("d", "readonly").objectStore("d").getAll();
        req.onsuccess = () => {
          const out: Record<string, string[]> = {};
          for (const d of req.result as Array<{ ref?: string; kind?: string }>) {
            if (d.ref && d.kind) (out[d.ref] ??= []).push(d.kind);
          }
          db.close();
          resolve(out);
        };
        req.onerror = () => {
          db.close();
          resolve({});
        };
      };
      open.onupgradeneeded = () => {
        /* the database did not exist: abort so we do not create an empty one */
        open.transaction?.abort();
      };
    } catch {
      resolve({});
    }
  });
}
