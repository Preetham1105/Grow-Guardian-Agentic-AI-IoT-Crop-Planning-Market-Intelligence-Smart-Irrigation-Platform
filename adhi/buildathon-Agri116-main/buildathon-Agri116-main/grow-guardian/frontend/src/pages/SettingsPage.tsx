import { useEffect, useState } from "react";
import { Save, Settings } from "lucide-react";
import { api } from "../lib/api";

interface SettingsPageProps {
  onSettingsSaved: () => void;
}

export function SettingsPage({ onSettingsSaved }: SettingsPageProps) {
  const [crops, setCrops] = useState<string[]>([]);
  const [form, setForm] = useState({
    farm_name: "Grow Guardian Mandya Plot",
    location: "Mandya, Karnataka",
    preferred_market: "Mandya",
    current_crop: "Tomato",
    soil_type: "Red Sandy Loam",
    area_hectares: 2.0,
    water_availability: "Medium",
    moisture_min_threshold: 38,
    moisture_target: 62,
    temp_max_threshold: 35,
    ph_min_threshold: 5.8,
    ph_max_threshold: 7.5,
    max_runtime_minutes: 25,
    simulation_enabled: true,
    esp32_device_id: "esp32-gg-01",
  });
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  useEffect(() => {
    api.getSettings().then((res) => {
      setCrops(res.available_crops);
      setForm({
        ...res.farm,
        max_runtime_minutes: res.pump_max_runtime_minutes,
      });
    });
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setMsg(null);
    try {
      await api.updateSettings({
        ...form,
        water_availability: form.water_availability as "Low" | "Medium" | "High",
      });
      onSettingsSaved();
      setMsg("Grow Guardian farm & safety settings updated in Firebase.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold text-emerald-950 flex items-center gap-2">
          <Settings className="h-5 w-5 text-emerald-700" /> Farm, Crop Thresholds & Safety Settings
        </h1>
        <p className="text-xs text-slate-600">
          Configure active vegetable crop, Karnataka market preference, irrigation thresholds, and max pump runtime.
        </p>
      </div>

      {msg && (
        <div className="rounded-xl bg-emerald-50 border border-emerald-200 p-3 text-xs font-semibold text-emerald-800">
          {msg}
        </div>
      )}

      <form onSubmit={handleSave} className="gg-card p-5 space-y-4 text-xs">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          <div>
            <label className="block font-semibold text-slate-700 mb-1">Farm Name</label>
            <input
              type="text"
              value={form.farm_name}
              onChange={(e) => setForm({ ...form, farm_name: e.target.value })}
              className="w-full rounded-xl border border-slate-200 px-3 py-2"
            />
          </div>
          <div>
            <label className="block font-semibold text-slate-700 mb-1">Location</label>
            <input
              type="text"
              value={form.location}
              onChange={(e) => setForm({ ...form, location: e.target.value })}
              className="w-full rounded-xl border border-slate-200 px-3 py-2"
            />
          </div>
          <div>
            <label className="block font-semibold text-slate-700 mb-1">Preferred Karnataka Market</label>
            <select
              value={form.preferred_market}
              onChange={(e) => setForm({ ...form, preferred_market: e.target.value })}
              className="w-full rounded-xl border border-slate-200 px-3 py-2"
            >
              <option value="Mandya">Mandya</option>
              <option value="Binny Mill">Bengaluru</option>
              <option value="Mysuru">Mysuru</option>
              <option value="Kolar">Kolar</option>
              <option value="Hubballi">Hubballi</option>
              <option value="Belagavi">Belagavi</option>
            </select>
          </div>
          <div>
            <label className="block font-semibold text-slate-700 mb-1">Active Vegetable Crop</label>
            <select
              value={form.current_crop}
              onChange={(e) => setForm({ ...form, current_crop: e.target.value })}
              className="w-full rounded-xl border border-slate-200 px-3 py-2"
            >
              {crops.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block font-semibold text-slate-700 mb-1">Min Moisture Auto-ON (%)</label>
            <input
              type="number"
              value={form.moisture_min_threshold}
              onChange={(e) => setForm({ ...form, moisture_min_threshold: Number(e.target.value) })}
              className="w-full rounded-xl border border-slate-200 px-3 py-2"
            />
          </div>
          <div>
            <label className="block font-semibold text-slate-700 mb-1">Target Moisture Auto-OFF (%)</label>
            <input
              type="number"
              value={form.moisture_target}
              onChange={(e) => setForm({ ...form, moisture_target: Number(e.target.value) })}
              className="w-full rounded-xl border border-slate-200 px-3 py-2"
            />
          </div>
          <div>
            <label className="block font-semibold text-slate-700 mb-1">Max Pump Runtime Limit (min)</label>
            <input
              type="number"
              min={1}
              max={180}
              value={form.max_runtime_minutes}
              onChange={(e) => setForm({ ...form, max_runtime_minutes: Number(e.target.value) })}
              className="w-full rounded-xl border border-slate-200 px-3 py-2"
            />
          </div>
          <div>
            <label className="block font-semibold text-slate-700 mb-1">Water Availability</label>
            <select
              value={form.water_availability}
              onChange={(e) => setForm({ ...form, water_availability: e.target.value })}
              className="w-full rounded-xl border border-slate-200 px-3 py-2"
            >
              <option value="Low">Low</option>
              <option value="Medium">Medium</option>
              <option value="High">High</option>
            </select>
          </div>
          <div>
            <label className="block font-semibold text-slate-700 mb-1">ESP32 Device ID</label>
            <input
              type="text"
              value={form.esp32_device_id}
              onChange={(e) => setForm({ ...form, esp32_device_id: e.target.value })}
              className="w-full rounded-xl border border-slate-200 px-3 py-2"
            />
          </div>
        </div>

        <label className="inline-flex items-center gap-2 font-semibold text-slate-700 cursor-pointer">
          <input
            type="checkbox"
            checked={form.simulation_enabled}
            onChange={(e) => setForm({ ...form, simulation_enabled: e.target.checked })}
            className="rounded border-slate-300"
          />
          Enable ESP32 Sensor & Pump Simulation Mode (recommended without physical hardware)
        </label>

        <div>
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-emerald-700 hover:bg-emerald-800 text-white font-semibold cursor-pointer"
          >
            <Save className="h-4 w-4" /> {saving ? "Saving..." : "Save Configuration"}
          </button>
        </div>
      </form>
    </div>
  );
}
