import React, { useCallback, useEffect, useState } from "react";
import {
  Calendar,
  CheckCircle2,
  Droplets,
  Layers,
  Leaf,
  Plus,
  Sprout,
  Trash2,
} from "lucide-react";
import {
  addCropLifecycleActivity,
  createCropLifecycle,
  deleteCropLifecycle,
  fetchCropLifecycles,
  formatClock,
  updateCropLifecycleStage,
} from "../services/api";
import type { CropLifecycleItem } from "../types/growGuardian";

const SOIL_OPTIONS = ["Loamy Soil", "Red Loam", "Black Cotton", "Sandy Loam", "Clay Loam"];
const CROP_OPTIONS = [
  "Tomato",
  "Onion",
  "Potato",
  "Beans",
  "Cabbage",
  "Cauliflower",
  "Carrot",
  "Brinjal",
  "Green Chilli",
  "Capsicum",
];

export default function CropGrowthTrackerView() {
  const [stages, setStages] = useState<string[]>([
    "Seed Preparation",
    "Germination",
    "Seedling",
    "Vegetative Growth",
    "Flowering",
    "Fruiting",
    "Harvesting",
  ]);
  const [crops, setCrops] = useState<CropLifecycleItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [showAddForm, setShowAddForm] = useState(false);

  const [cropName, setCropName] = useState("Tomato");
  const [variety, setVariety] = useState("Arka Rakshak F1");
  const [areaAcres, setAreaAcres] = useState(1.0);
  const [soilType, setSoilType] = useState("Red Loam");
  const [plantingDate, setPlantingDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [harvestDate, setHarvestDate] = useState(() => {
    const d = new Date(Date.now() + 75 * 86400 * 1000);
    return d.toISOString().slice(0, 10);
  });
  const [notes, setNotes] = useState("");

  // Per-crop quick activity form state
  const [actTargetId, setActTargetId] = useState<number | null>(null);
  const [actType, setActType] = useState<"irrigation" | "fertilizer" | "inspection" | "harvest">(
    "fertilizer"
  );
  const [actTitle, setActTitle] = useState("");
  const [actQty, setActQty] = useState("25");
  const [actUnit, setActUnit] = useState("kg");

  const loadLifecycles = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetchCropLifecycles();
      if (res.stages?.length) setStages(res.stages);
      setCrops(res.crops || []);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadLifecycles();
  }, [loadLifecycles]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    await createCropLifecycle({
      crop_name: cropName,
      variety,
      area_acres: areaAcres,
      soil_type: soilType,
      planting_date: plantingDate,
      expected_harvest_date: harvestDate,
      notes,
    });
    setShowAddForm(false);
    setNotes("");
    await loadLifecycles();
  };

  const handleStageChange = async (id: number, idx: number) => {
    await updateCropLifecycleStage(id, {
      current_stage_index: idx,
      status: idx >= stages.length - 1 ? "harvested" : "active",
    });
    await loadLifecycles();
  };

  const handleLogActivity = async (e: React.FormEvent, cropId: number) => {
    e.preventDefault();
    if (!actTitle.trim()) return;
    await addCropLifecycleActivity(cropId, {
      activity_type: actType,
      title: actTitle.trim(),
      quantity: Number(actQty) || 0,
      unit: actUnit.trim(),
    });
    setActTitle("");
    setActTargetId(null);
    await loadLifecycles();
  };

  const handleDelete = async (id: number) => {
    await deleteCropLifecycle(id);
    await loadLifecycles();
  };

  return (
    <div className="space-y-5">
      {/* Header + Add Crop Batch Button */}
      <section className="gg-card p-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#EAF3EC] text-[#276B4E]">
              <Layers className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-lg font-extrabold text-[#17251D]">
                Crop Growth Tracker — Full Cultivation Lifecycle
              </h2>
              <p className="text-xs text-[#77857B]">
                Track planting dates, 7-stage crop progress, irrigation &amp; fertilizer logs, and expected harvest timelines
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={() => setShowAddForm((s) => !s)}
            className="gg-btn-primary inline-flex items-center gap-1.5 px-4 py-2 text-xs"
          >
            <Plus className="h-4 w-4" />
            {showAddForm ? "Close Form" : "Add New Crop Batch"}
          </button>
        </div>

        {showAddForm && (
          <form
            onSubmit={handleCreate}
            className="mt-4 grid grid-cols-1 gap-3 border-t border-[#E9E8DC] pt-4 sm:grid-cols-3 lg:grid-cols-6"
          >
            <label className="text-xs font-medium text-[#77857B]">
              Crop Name
              <select
                value={cropName}
                onChange={(e) => setCropName(e.target.value)}
                className="mt-1 w-full rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-2.5 py-2 text-xs font-semibold text-[#17251D]"
              >
                {CROP_OPTIONS.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </label>
            <label className="text-xs font-medium text-[#77857B]">
              Variety / Hybrid
              <input
                type="text"
                value={variety}
                onChange={(e) => setVariety(e.target.value)}
                required
                className="mt-1 w-full rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-2.5 py-2 text-xs text-[#17251D]"
              />
            </label>
            <label className="text-xs font-medium text-[#77857B]">
              Area (Acres)
              <input
                type="number"
                min={0.1}
                step={0.1}
                value={areaAcres}
                onChange={(e) => setAreaAcres(Number(e.target.value) || 1)}
                className="mt-1 w-full rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-2.5 py-2 font-mono text-xs text-[#17251D]"
              />
            </label>
            <label className="text-xs font-medium text-[#77857B]">
              Soil Type
              <select
                value={soilType}
                onChange={(e) => setSoilType(e.target.value)}
                className="mt-1 w-full rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-2.5 py-2 text-xs text-[#17251D]"
              >
                {SOIL_OPTIONS.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            </label>
            <label className="text-xs font-medium text-[#77857B]">
              Planting Date
              <input
                type="date"
                value={plantingDate}
                onChange={(e) => setPlantingDate(e.target.value)}
                required
                className="mt-1 w-full rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-2.5 py-2 text-xs text-[#17251D]"
              />
            </label>
            <label className="text-xs font-medium text-[#77857B]">
              Expected Harvest
              <input
                type="date"
                value={harvestDate}
                onChange={(e) => setHarvestDate(e.target.value)}
                className="mt-1 w-full rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-2.5 py-2 text-xs text-[#17251D]"
              />
            </label>
            <label className="text-xs font-medium text-[#77857B] sm:col-span-2 lg:col-span-5">
              Field Plot Notes
              <input
                type="text"
                value={notes}
                placeholder="e.g., Polyhouse Plot B — Drip spacing 45cm, raised mulch beds"
                onChange={(e) => setNotes(e.target.value)}
                className="mt-1 w-full rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-3 py-2 text-xs text-[#17251D]"
              />
            </label>
            <div className="flex items-end">
              <button type="submit" className="gg-btn-primary w-full px-4 py-2 text-xs">
                Save Crop Batch
              </button>
            </div>
          </form>
        )}
      </section>

      {/* Active Crop Lifecycle Cards */}
      {loading ? (
        <div className="gg-card p-8 text-center text-xs text-[#77857B]">
          Loading cultivated crops...
        </div>
      ) : crops.length === 0 ? (
        <div className="gg-card p-10 text-center">
          <Sprout className="mx-auto h-10 w-10 text-[#276B4E]" />
          <h3 className="mt-3 text-base font-bold text-[#17251D]">No Active Crop Batches Tracked Yet</h3>
          <p className="mt-1 text-xs text-[#77857B]">
            Click "Add New Crop Batch" above to track Seed Preparation through Harvesting stages, fertilizer applications, and irrigation schedules.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {crops.map((c) => (
            <article key={c.id} className="gg-card p-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-base font-extrabold text-[#17251D]">
                      {c.crop_name} ({c.variety})
                    </h3>
                    <span className="gg-badge bg-[#EAF3EC] text-[#0B3022]">
                      {c.area_acres} ac &bull; {c.soil_type}
                    </span>
                    <span className="gg-badge bg-[#A6D65A] text-[#0B3022] font-bold">
                      {c.current_stage_name} ({c.progress_pct}%)
                    </span>
                  </div>
                  <p className="mt-1 flex flex-wrap items-center gap-3 text-xs text-[#77857B]">
                    <span className="inline-flex items-center gap-1">
                      <Calendar className="h-3.5 w-3.5 text-[#276B4E]" />
                      Planted: <strong>{c.planting_date}</strong>
                    </span>
                    <span>
                      Expected Harvest: <strong>{c.expected_harvest_date || "TBD"}</strong>
                    </span>
                    {c.notes && <span>&bull; {c.notes}</span>}
                  </p>
                </div>

                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setActTargetId(actTargetId === c.id ? null : c.id)}
                    className="gg-btn-secondary inline-flex items-center gap-1 px-3 py-1.5 text-xs"
                  >
                    <Leaf className="h-3.5 w-3.5" />
                    Log Activity
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDelete(c.id)}
                    className="rounded-xl border border-red-200 bg-red-50 p-2 text-red-600 hover:bg-red-100"
                    title="Delete Crop Batch"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>

              {/* Visual Progress Bar + 7 Growth Stage Steps */}
              <div className="mt-4">
                <div className="h-2.5 w-full overflow-hidden rounded-full bg-[#EAF3EC]">
                  <div
                    className="h-full rounded-full bg-[#276B4E] transition-all duration-300"
                    style={{ width: `${c.progress_pct}%` }}
                  />
                </div>
                <div className="mt-3 grid grid-cols-2 gap-1.5 sm:grid-cols-4 lg:grid-cols-7">
                  {stages.map((st, idx) => {
                    const completed = idx < c.current_stage_index;
                    const current = idx === c.current_stage_index;
                    return (
                      <button
                        key={st}
                        type="button"
                        onClick={() => handleStageChange(c.id, idx)}
                        className={`flex items-center gap-1.5 rounded-xl border px-2.5 py-2 text-left text-[11px] font-semibold transition-all ${
                          current
                            ? "border-[#276B4E] bg-[#0B3022] text-white"
                            : completed
                              ? "border-[#cce2cf] bg-[#EAF3EC] text-[#0B3022]"
                              : "border-[#E9E8DC] bg-[#F7F8F5] text-[#77857B] hover:border-[#276B4E]"
                        }`}
                      >
                        <CheckCircle2
                          className={`h-3.5 w-3.5 shrink-0 ${
                            current
                              ? "text-[#A6D65A]"
                              : completed
                                ? "text-[#276B4E]"
                                : "opacity-40"
                          }`}
                        />
                        <span className="truncate">{st}</span>
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* Log Fertilizer / Irrigation Activity Form */}
              {actTargetId === c.id && (
                <form
                  onSubmit={(e) => handleLogActivity(e, c.id)}
                  className="mt-4 grid grid-cols-1 gap-2.5 rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] p-3.5 sm:grid-cols-5"
                >
                  <select
                    value={actType}
                    onChange={(e) => {
                      const v = e.target.value as "irrigation" | "fertilizer" | "inspection" | "harvest";
                      setActType(v);
                      setActUnit(v === "irrigation" ? "L" : "kg");
                    }}
                    className="rounded-lg border border-[#E9E8DC] bg-white px-2.5 py-1.5 text-xs font-semibold"
                  >
                    <option value="fertilizer">Fertilizer Application</option>
                    <option value="irrigation">Irrigation Log</option>
                    <option value="inspection">Field Inspection</option>
                    <option value="harvest">Harvest Batch</option>
                  </select>
                  <input
                    type="text"
                    required
                    value={actTitle}
                    onChange={(e) => setActTitle(e.target.value)}
                    placeholder="e.g., Applied NPK 19:19:19 foliar"
                    className="rounded-lg border border-[#E9E8DC] bg-white px-2.5 py-1.5 text-xs sm:col-span-2"
                  />
                  <div className="flex gap-1.5">
                    <input
                      type="number"
                      min={0}
                      step={0.5}
                      value={actQty}
                      onChange={(e) => setActQty(e.target.value)}
                      className="w-20 rounded-lg border border-[#E9E8DC] bg-white px-2 py-1.5 font-mono text-xs"
                    />
                    <input
                      type="text"
                      value={actUnit}
                      onChange={(e) => setActUnit(e.target.value)}
                      placeholder="kg / L"
                      className="w-16 rounded-lg border border-[#E9E8DC] bg-white px-2 py-1.5 text-xs"
                    />
                  </div>
                  <button type="submit" className="gg-btn-primary px-3 py-1.5 text-xs">
                    Log Entry
                  </button>
                </form>
              )}

              {/* Activity Timeline */}
              {c.activities?.length > 0 && (
                <div className="mt-4 border-t border-[#E9E8DC] pt-3">
                  <p className="mb-2 text-[11px] font-bold uppercase text-[#77857B]">
                    Recent Activity Ledger ({c.activities.length})
                  </p>
                  <div className="space-y-1.5">
                    {c.activities.slice(0, 5).map((act) => (
                      <div
                        key={act.id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-[#F7F8F5] px-3 py-2 text-xs"
                      >
                        <div className="flex items-center gap-2">
                          <Droplets className="h-3.5 w-3.5 text-[#276B4E]" />
                          <span className="rounded bg-[#EAF3EC] px-1.5 py-0.5 text-[10px] font-bold uppercase text-[#0B3022]">
                            {act.activity_type}
                          </span>
                          <span className="font-semibold text-[#17251D]">{act.title}</span>
                          {act.quantity > 0 && (
                            <span className="font-mono text-[#276B4E]">
                              ({act.quantity} {act.unit})
                            </span>
                          )}
                        </div>
                        <span className="font-mono text-[#77857B]">{formatClock(act.created_at)}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
