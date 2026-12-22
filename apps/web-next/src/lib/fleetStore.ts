import { migrateTruck, sampleTrucks, type Truck } from "./fleet";

/**
 * The fleet lives in the same browser database the current Portline app uses ("portline-trucks", store "t"),
 * so both apps show the same vehicles. The first visit seeds the same eight sample trucks.
 */
const DB = "portline-trucks";
const SEED_FLAG = "pl-seed";

function open(): Promise<IDBDatabase | null> {
  return new Promise((resolve) => {
    try {
      const r = indexedDB.open(DB, 1);
      r.onupgradeneeded = () => {
        r.result.createObjectStore("t", { keyPath: "id" });
      };
      r.onsuccess = () => resolve(r.result);
      r.onerror = () => resolve(null);
    } catch {
      resolve(null);
    }
  });
}

function getAll(db: IDBDatabase): Promise<Truck[]> {
  return new Promise((resolve) => {
    try {
      const q = db.transaction("t").objectStore("t").getAll();
      q.onsuccess = () => resolve((q.result as Truck[]) ?? []);
      q.onerror = () => resolve([]);
    } catch {
      resolve([]);
    }
  });
}

export function putTruck(t: Truck): Promise<void> {
  return new Promise((resolve) => {
    void open().then((db) => {
      if (!db) return resolve();
      try {
        const tx = db.transaction("t", "readwrite");
        tx.objectStore("t").put(JSON.parse(JSON.stringify(t)));
        tx.oncomplete = () => {
          db.close();
          resolve();
        };
        tx.onerror = tx.onabort = () => {
          db.close();
          resolve();
        };
      } catch {
        resolve();
      }
    });
  });
}

export async function loadTrucks(): Promise<Truck[]> {
  const now = new Date().toISOString();
  const db = await open();
  if (!db) return sampleTrucks(now).map((t) => migrateTruck(t, now));
  let rows = await getAll(db);
  db.close();
  let seeded = false;
  try {
    seeded = !!localStorage.getItem(SEED_FLAG);
  } catch {
    /* treat as not seeded */
  }
  if (!rows.length && !seeded) {
    rows = sampleTrucks(now);
    try {
      localStorage.setItem(SEED_FLAG, "1");
    } catch {
      /* seeds again next visit */
    }
    await Promise.all(rows.map(putTruck));
  }
  return rows.map((t) => migrateTruck(t, now));
}
