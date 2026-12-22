/**
 * seed-firebase.mjs
 * Populates Firebase Realtime Database with clean Grow Guardian agricultural schema.
 * Usage: node scripts/seed-firebase.mjs
 */
import { initializeApp } from "firebase/app";
import { getDatabase, ref, set } from "firebase/database";

const firebaseConfig = {
  apiKey: "AIzaSyA0v6MgduPFUY1wOdDmvXkklP8ocWVnreE",
  authDomain: "smart-polyhouse-dc97b.firebaseapp.com",
  databaseURL: "https://smart-polyhouse-dc97b-default-rtdb.asia-southeast1.firebasedatabase.app",
  projectId: "smart-polyhouse-dc97b",
  storageBucket: "smart-polyhouse-dc97b.firebasestorage.app",
  messagingSenderId: "1001801846441",
  appId: "1:1001801846441:web:19cf298455d8edd61a23b8",
};

const app = initializeApp(firebaseConfig);
const db = getDatabase(app);

async function seed() {
  console.log("Seeding Grow Guardian Firebase Realtime Database...");

  await set(ref(db, "farm"), {
    farmId: "farm-mandya-01",
    name: "Grow Guardian Mandya Plot",
    location: "Mandya, Karnataka",
    state: "Karnataka",
    district: "Mandya",
    preferredMarket: "Mandya",
    areaHectares: 2.0,
    soilType: "Red Sandy Loam",
    currentCrop: "Tomato",
    waterAvailability: "Medium",
    moistureMinThreshold: 40,
    moistureTarget: 65,
    tempMaxThreshold: 35,
    phMinThreshold: 5.8,
    phMaxThreshold: 7.4,
    simulationEnabled: true,
    esp32DeviceId: "esp32-gg-01",
  });

  await set(ref(db, "sensors"), {
    temperature: 27.4,
    humidity: 64.5,
    soilMoisture: 44.2,
    soilPh: 6.52,
    nitrogen: 86,
    phosphorus: 54,
    potassium: 58,
    rainfall: 72,
    source: "simulation",
    dataType: "simulated",
    deviceId: "esp32-gg-01-sim",
    recordedAt: new Date().toISOString(),
  });

  await set(ref(db, "controls"), {
    mode: "Auto",
    pumpOn: false,
    emergencyStop: false,
    safetyAuthorized: false,
    maxRuntimeMinutes: 25,
    isSimulated: true,
    hardwareConnected: false,
    lastReason: "Initialized in safe Automatic OFF state.",
    updatedAt: new Date().toISOString(),
  });

  console.log("Done! Clean Grow Guardian Firebase nodes seeded.");
  process.exit(0);
}

seed().catch((err) => {
  console.error("Seed failed:", err);
  process.exit(1);
});
