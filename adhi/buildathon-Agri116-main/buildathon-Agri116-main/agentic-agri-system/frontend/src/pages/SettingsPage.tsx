import { useEffect, useState } from "react";
import { Plus, Save, Settings } from "lucide-react";
import { api } from "../lib/api";
import type { Farm } from "../types/agri";

interface SettingsPageProps {
  farm: Farm;
  onFarmUpdated: () => void;
  onSelectFarm: (farmId: number) => void;
}

export function SettingsPage({ farm, onFarmUpdated, onSelectFarm }: SettingsPageProps) {
  const [form, setForm] = useState({
    name: farm.name,
    location_name: farm.location_name,
    latitude: farm.latitude,
    longitude: farm.longitude,
    area_hectares: farm.area_hectares,
    soil_type: farm.soil_type,
    current_crop: farm.current_crop,
    moisture_min_threshold: farm.moisture_min_threshold,
    moisture_max_threshold: farm.moisture_max_threshold,
    temp_max_threshold: farm.temp_max_threshold,
    ph_min_threshold: farm.ph_min_threshold,
    ph_max_threshold: farm.ph_max_threshold,
    esp32_device_id: farm.esp32_device_id,
    simulation_enabled: farm.simulation_enabled,
  });

  const [newFarmName, setNewFarmName] = useState("");
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setForm({
      name: farm.name,
      location_name: farm.location_name,
      latitude: farm.latitude,
      longitude: farm.longitude,
      area_hectares: farm.area_hectares,
      soil_type: farm.soil_type,
      current_crop: farm.current_crop,
      moisture_min_threshold: farm.moisture_min_threshold,
      moisture_max_threshold: farm.moisture_max_threshold,
      temp_max_threshold: farm.temp_max_threshold,
      ph_min_threshold: farm.ph_min_threshold,
      ph_max_threshold: farm.ph_max_threshold,
      esp32_device_id: farm.esp32_device_id,
      simulation_enabled: farm.simulation_enabled,
    });
  }, [farm]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setMessage(null);
    setError(null);
    try {
      await api.updateFarm(farm.id, form);
      onFarmUpdated();
      setMessage("Farm thresholds and configuration saved.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Update failed.");
    } finally {
      setSaving(false);
    }
  };

  const handleCreateFarm = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newFarmName.trim()) return;
    setError(null);
    try {
      const created = await api.createFarm({
        name: newFarmName.trim(),
        location_name: form.location_name,
        latitude: form.latitude,
        longitude: form.longitude,
        area_hectares: 1.5,
        soil_type: "Loamy",
        current_crop: "maize",
        water_tank_capacity_liters: 8000,
        water_available_liters: 6500,
      });
      setNewFarmName("");
      onFarmUpdated();
      onSelectFarm(created.id);
      setMessage(`Created new farm '${created.name}'.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create farm.");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold text-emerald-950 flex items-center gap-2">
          <Settings className="h-5 w-5 text-emerald-700" /> Farm Thresholds & System Settings
        </h1>
        <p className="text-xs text-slate-600">
          Configure crop profile, alert limits, coordinates for Weather API, and ESP32 simulation options.
        </p>
      </div>

      {message && (
        <div className="rounded-xl bg-emerald-50 border border-emerald-200 p-3 text-xs font-medium text-emerald-800">
          {message}
        </div>
      )}
      {error && (
        <div className="rounded-xl bg-red-50 border border-red-200 p-3 text-xs font-medium text-red-700">
          {error}
        </div>
      )}

      <form onSubmit={handleSave} className="agri-card p-5 space-y-4">
        <h2 className="font-semibold text-slate-900">Active Farm Configuration ({farm.name})</h2>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 text-xs">
          <div>
            <label className="block font-semibold text-slate-700 mb-1">Farm Name</label>
            <input
              type="text"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              className="w-full rounded-xl border border-slate-200 px-3 py-2"
            />
          </div>
          <div>
            <label className="block font-semibold text-slate-700 mb-1">Active Crop</label>
            <input
              type="text"
              value={form.current_crop}
              onChange={(e) => setForm({ ...form, current_crop: e.target.value })}
              className="w-full rounded-xl border border-slate-200 px-3 py-2"
            />
          </div>
          <div>
            <label className="block font-semibold text-slate-700 mb-1">Location Name</label>
            <input
              type="text"
              value={form.location_name}
              onChange={(e) => setForm({ ...form, location_name: e.target.value })}
              className="w-full rounded-xl border border-slate-200 px-3 py-2"
            />
          </div>
          <div>
            <label className="block font-semibold text-slate-700 mb-1">Latitude</label>
            <input
              type="number"
              step="0.0001"
              value={form.latitude}
              onChange={(e) => setForm({ ...form, latitude: Number(e.target.value) })}
              className="w-full rounded-xl border border-slate-200 px-3 py-2"
            />
          </div>
          <div>
            <label className="block font-semibold text-slate-700 mb-1">Longitude</label>
            <input
              type="number"
              step="0.0001"
              value={form.longitude}
              onChange={(e) => setForm({ ...form, longitude: Number(e.target.value) })}
              className="w-full rounded-xl border border-slate-200 px-3 py-2"
            />
          </div>
          <div>
            <label className="block font-semibold text-slate-700 mb-1">Area (Hectares)</label>
            <input
              type="number"
              step="0.1"
              value={form.area_hectares}
              onChange={(e) => setForm({ ...form, area_hectares: Number(e.target.value) })}
              className="w-full rounded-xl border border-slate-200 px-3 py-2"
            />
          </div>
          <div>
            <label className="block font-semibold text-slate-700 mb-1">Min Moisture Alert (%)</label>
            <input
              type="number"
              step="1"
              value={form.moisture_min_threshold}
              onChange={(e) => setForm({ ...form, moisture_min_threshold: Number(e.target.value) })}
              className="w-full rounded-xl border border-slate-200 px-3 py-2"
            />
          </div>
          <div>
            <label className="block font-semibold text-slate-700 mb-1">Max Temp Alert (°C)</label>
            <input
              type="number"
              step="0.5"
              value={form.temp_max_threshold}
              onChange={(e) => setForm({ ...form, temp_max_threshold: Number(e.target.value) })}
              className="w-full rounded-xl border border-slate-200 px-3 py-2"
            />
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

        <label className="inline-flex items-center gap-2 text-xs font-semibold text-slate-700 cursor-pointer">
          <input
            type="checkbox"
            checked={form.simulation_enabled}
            onChange={(e) => setForm({ ...form, simulation_enabled: e.target.checked })}
            className="rounded border-slate-300"
          />
          Enable IoT Simulation Mode when physical ESP32 hardware is offline
        </label>

        <div>
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-emerald-700 hover:bg-emerald-800 text-white text-xs font-semibold cursor-pointer"
          >
            <Save className="h-4 w-4" /> {saving ? "Saving..." : "Save Farm Settings"}
          </button>
        </div>
      </form>

      <form onSubmit={handleCreateFarm} className="agri-card p-5 flex flex-wrap items-end gap-3">
        <div className="flex-1 min-w-[220px]">
          <label className="block text-xs font-semibold text-slate-700 mb-1">Add New Field / Farm Plot</label>
          <input
            type="text"
            placeholder="e.g., North Polyhouse Plot B"
            value={newFarmName}
            onChange={(e) => setNewFarmName(e.target.value)}
            className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
          />
        </div>
        <button
          type="submit"
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-50 hover:bg-emerald-100 border border-emerald-200 text-emerald-900 text-xs font-semibold cursor-pointer"
        >
          <Plus className="h-4 w-4" /> Create Farm
        </button>
      </form>
    </div>
  );
}
