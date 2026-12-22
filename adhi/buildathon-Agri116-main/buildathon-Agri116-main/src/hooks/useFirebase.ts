/**
 * useFirebase — Real-time Firebase RTDB hook for Grow Guardian
 *
 * READS (Firebase → UI):
 *   sensors/temperature    number  °C (DHT22)
 *   sensors/humidity       number  %  (DHT22)
 *   sensors/soilMoisture   number  %
 *   sensors/soilPh         number  pH
 *   sensors/dataType       "measured" | "simulated"
 *   controls/mode          "Auto" | "Manual"
 *   controls/pumpOn        boolean
 *   controls/emergencyStop boolean
 *   controls/isSimulated   boolean
 */

import { useEffect, useState } from "react";
import { onValue, ref, set } from "firebase/database";
import { db } from "@/lib/firebase";
import { toast } from "sonner";

export type Mode = "Auto" | "Manual";

export interface FirebaseState {
  temp: number;
  humidity: number;
  soilMoisture: number;
  soilPh: number;
  dataType: "measured" | "simulated";
  lastUpdated: string | null;

  mode: Mode;
  pumpOn: boolean;
  emergencyStop: boolean;
  isSimulated: boolean;

  connected: boolean;
  loading: boolean;

  setMode: (mode: Mode) => Promise<void>;
  setPumpOn: (on: boolean) => Promise<void>;
}

const DEFAULTS = {
  temp: 27.4,
  humidity: 64.5,
  soilMoisture: 44.2,
  soilPh: 6.5,
  dataType: "simulated" as const,
  mode: "Auto" as Mode,
  pumpOn: false,
  emergencyStop: false,
  isSimulated: true,
};

function parseNum(val: unknown): number | null {
  if (typeof val === "number" && !Number.isNaN(val)) return val;
  if (typeof val === "string") {
    const parsed = parseFloat(val);
    if (!Number.isNaN(parsed)) return parsed;
  }
  return null;
}

function parseBool(val: unknown): boolean | null {
  if (typeof val === "boolean") return val;
  if (typeof val === "string") {
    if (val.toLowerCase() === "true" || val === "1") return true;
    if (val.toLowerCase() === "false" || val === "0") return false;
  }
  if (typeof val === "number") return val !== 0;
  return null;
}

export function useFirebase(): FirebaseState {
  const [temp, setTemp] = useState(DEFAULTS.temp);
  const [humidity, setHumidity] = useState(DEFAULTS.humidity);
  const [soilMoisture, setSoilMoisture] = useState(DEFAULTS.soilMoisture);
  const [soilPh, setSoilPh] = useState(DEFAULTS.soilPh);
  const [dataType, setDataType] = useState<"measured" | "simulated">(DEFAULTS.dataType);
  const [lastUpdated, setLastUpdated] = useState<string | null>(null);

  const [mode, setModeState] = useState<Mode>(DEFAULTS.mode);
  const [pumpOn, setPumpOnState] = useState(DEFAULTS.pumpOn);
  const [emergencyStop, setEmergencyStop] = useState(DEFAULTS.emergencyStop);
  const [isSimulated, setIsSimulated] = useState(DEFAULTS.isSimulated);
  const [connected, setConnected] = useState(false);
  const [loading, setLoading] = useState(true);

  function markArrived() {
    setLoading(false);
    setConnected(true);
    setLastUpdated(
      new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }),
    );
  }

  useEffect(() => {
    const connectedRef = ref(db, ".info/connected");
    const unsubConnected = onValue(connectedRef, (snap) => {
      if (snap.val()) {
        setConnected(true);
        setLoading(false);
      }
    });

    const sensorsRef = ref(db, "sensors");
    const unsubSensors = onValue(
      sensorsRef,
      (snap) => {
        const data = snap.val();
        if (!data) return;

        const tVal = parseNum(data.temperature);
        if (tVal !== null) setTemp(Number(tVal.toFixed(1)));

        const hVal = parseNum(data.humidity);
        if (hVal !== null) setHumidity(Number(hVal.toFixed(1)));

        const mVal = parseNum(data.soilMoisture);
        if (mVal !== null) setSoilMoisture(Number(mVal.toFixed(1)));

        const pVal = parseNum(data.soilPh);
        if (pVal !== null) setSoilPh(Number(pVal.toFixed(2)));

        if (data.dataType === "measured" || data.dataType === "simulated") {
          setDataType(data.dataType);
        }

        markArrived();
      },
      (err) => {
        console.error("Firebase sensors listener error:", err);
      },
    );

    const controlsRef = ref(db, "controls");
    const unsubControls = onValue(controlsRef, (snap) => {
      const c = snap.val();
      if (!c) return;
      if (c.mode === "Auto" || c.mode === "Manual") setModeState(c.mode);
      const pOn = parseBool(c.pumpOn);
      if (pOn !== null) setPumpOnState(pOn);
      const eStop = parseBool(c.emergencyStop);
      if (eStop !== null) setEmergencyStop(eStop);
      const sim = parseBool(c.isSimulated);
      if (sim !== null) setIsSimulated(sim);
      markArrived();
    });

    return () => {
      unsubConnected();
      unsubSensors();
      unsubControls();
    };
  }, []);

  async function writeControl<T>(path: string, value: T) {
    try {
      await set(ref(db, path), value);
    } catch (err) {
      toast.error("Could not sync pump control to Firebase.");
      throw err;
    }
  }

  const setMode = async (m: Mode) => {
    const prev = mode;
    setModeState(m);
    try {
      await writeControl("controls/mode", m);
    } catch (err) {
      setModeState(prev);
      throw err;
    }
  };

  const setPumpOn = async (on: boolean) => {
    const prev = pumpOn;
    setPumpOnState(on);
    try {
      await writeControl("controls/pumpOn", on);
    } catch (err) {
      setPumpOnState(prev);
      throw err;
    }
  };

  return {
    temp,
    humidity,
    soilMoisture,
    soilPh,
    dataType,
    lastUpdated,
    mode,
    pumpOn,
    emergencyStop,
    isSimulated,
    connected,
    loading,
    setMode,
    setPumpOn,
  };
}
