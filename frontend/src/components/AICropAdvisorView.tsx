import React, { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  Award,
  CheckCircle2,
  Droplets,
  History,
  Info,
  Plus,
  RefreshCw,
  ShieldAlert,
  Sprout,
  Trash2,
  TrendingUp,
  Users,
  X,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  createRotationRecord,
  deleteRotationRecord,
  fetchCropRecommendations,
  fetchRegionalDistribution,
  fetchRotationHistory,
} from "../services/api";
import type {
  CropRecommendation,
  CropRecommendResponse,
  CropRotationRecord,
  RegionalDistributionResponse,
  SensorReading,
} from "../types/growGuardian";

interface AICropAdvisorViewProps {
  defaultDistrict?: string;
  farmerName?: string;
  farmName?: string;
  latestSensor?: SensorReading | null;
  onRefreshAlerts?: () => void;
}

const SOIL_TYPES = ["Loamy Soil", "Red Loam", "Black Cotton", "Sandy Loam", "Clay Loam"];
const CROP_CHOICES = [
  "Tomato",
  "Beans",
  "Onion",
  "Potato",
  "Cabbage",
  "Cauliflower",
  "Carrot",
  "Brinjal",
  "Green Chilli",
  "Capsicum",
  "Ladies Finger",
  "Cucumbar(Kheera)",
];

function suitabilityBadgeClasses(score: number): string {
  if (score >= 80) return "bg-[#EAF3EC] text-[#0B3022] border-[#cce2cf]";
  if (score >= 60) return "bg-amber-50 text-amber-800 border-amber-200";
  return "bg-slate-100 text-slate-700 border-slate-200";
}

function suitabilityBarColor(score: number): string {
  if (score >= 80) return "bg-[#276B4E]";
  if (score >= 60) return "bg-[#F59E0B]";
  return "bg-slate-400";
}

function marketRiskBadgeClasses(risk?: string): string {
  if (risk === "High") return "bg-red-50 text-[#EF4444] border-red-200";
  if (risk === "Moderate") return "bg-amber-50 text-amber-800 border-amber-200";
  return "bg-[#EAF3EC] text-[#0B3022] border-[#cce2cf]";
}

export default function AICropAdvisorView({
  defaultDistrict = "Mandya",
  farmerName = "Ravi Kumar",
  farmName = "Mandya Polyhouse Plot #1",
  latestSensor,
  onRefreshAlerts,
}: AICropAdvisorViewProps) {
  const [district, setDistrict] = useState(defaultDistrict);
  const [soilType, setSoilType] = useState("Loamy Soil");
  const [areaAcres, setAreaAcres] = useState(1.0);
  const [moistureInput, setMoistureInput] = useState<string>("");
  const [tempInput, setTempInput] = useState<string>("");
  const [humidityInput, setHumidityInput] = useState<string>("");
  const [phInput, setPhInput] = useState<string>("");
  const [waterInput, setWaterInput] = useState<string>("");
  const [nitrogenN, setNitrogenN] = useState<string>("");
  const [phosphorusP, setPhosphorusP] = useState<string>("");
  const [potassiumK, setPotassiumK] = useState<string>("");

  const [data, setData] = useState<CropRecommendResponse | null>(null);
  const [distribution, setDistribution] = useState<RegionalDistributionResponse | null>(null);
  const [rotations, setRotations] = useState<CropRotationRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedDetail, setSelectedDetail] = useState<CropRecommendation | null>(null);

  // Add past crop rotation state
  const [showRotForm, setShowRotForm] = useState(false);
  const [rotCrop, setRotCrop] = useState("Tomato");
  const [rotSeason, setRotSeason] = useState<"Kharif" | "Rabi" | "Zaid">("Kharif");
  const [rotYear, setRotYear] = useState(2026);
  const [rotStart, setRotStart] = useState("2026-06-15");
  const [rotEnd, setRotEnd] = useState("2026-09-20");
  const [rotNotes, setRotNotes] = useState("");
  const [savingRot, setSavingRot] = useState(false);

  const loadRecommendations = useCallback(async () => {
    setLoading(true);
    try {
      const [recRes, distRes, rotRes] = await Promise.all([
        fetchCropRecommendations({
          state: "Karnataka",
          district: district || undefined,
          soil_type: soilType,
          area_acres: areaAcres || 1.0,
          soil_moisture: moistureInput ? Number(moistureInput) : latestSensor?.soil_moisture,
          temperature: tempInput ? Number(tempInput) : latestSensor?.temperature,
          humidity: humidityInput ? Number(humidityInput) : latestSensor?.humidity,
          soil_ph: phInput ? Number(phInput) : latestSensor?.soil_ph,
          water_availability_pct: waterInput
            ? Number(waterInput)
            : latestSensor?.water_availability_pct,
          nitrogen_n: nitrogenN ? Number(nitrogenN) : undefined,
          phosphorus_p: phosphorusP ? Number(phosphorusP) : undefined,
          potassium_k: potassiumK ? Number(potassiumK) : undefined,
          farmer_id: farmerName,
          plot_id: farmName,
          include_trends: true,
        }),
        fetchRegionalDistribution("Karnataka", district || defaultDistrict),
        fetchRotationHistory(farmerName, farmName),
      ]);
      setData(recRes);
      setDistribution(recRes.regional_distribution || distRes);
      setRotations(rotRes.records || []);
      if (onRefreshAlerts) onRefreshAlerts();
    } catch {
      setData(null);
    } finally {
      setLoading(false);
    }
  }, [
    district,
    defaultDistrict,
    soilType,
    areaAcres,
    moistureInput,
    tempInput,
    humidityInput,
    phInput,
    waterInput,
    nitrogenN,
    phosphorusP,
    potassiumK,
    farmerName,
    farmName,
    latestSensor,
    onRefreshAlerts,
  ]);

  useEffect(() => {
    loadRecommendations();
  }, [loadRecommendations]);

  const handleSyncFromLive = () => {
    setMoistureInput("");
    setTempInput("");
    setHumidityInput("");
    setPhInput("");
    setWaterInput("");
    setNitrogenN("");
    setPhosphorusP("");
    setPotassiumK("");
  };

  const handleAddRotation = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingRot(true);
    try {
      await createRotationRecord({
        farmer_id: farmerName,
        plot_id: farmName,
        crop_name: rotCrop,
        season: rotSeason,
        year: rotYear,
        start_date: rotStart,
        end_date: rotEnd,
        yield_notes: rotNotes,
      });
      setShowRotForm(false);
      setRotNotes("");
      await loadRecommendations();
    } finally {
      setSavingRot(false);
    }
  };

  const handleDeleteRotation = async (id: number) => {
    await deleteRotationRecord(id);
    await loadRecommendations();
  };

  const satAlerts = data?.saturation_alerts || distribution?.saturation_alerts || [];

  return (
    <div className="space-y-5">
      {/* Farm & Market Interactive Inputs Bar */}
      <section className="gg-card p-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2">
              <Sprout className="h-5 w-5 text-[#276B4E]" />
              <h2 className="text-lg font-extrabold text-[#17251D]">
                AI Crop Intelligence — Multi-Crop Suitability, Market Risk &amp; Rotation Planner
              </h2>
            </div>
            <p className="mt-1 text-xs text-[#77857B]">
              Evaluates soil, climate, tank water, crop rotation hygiene &amp; {district || defaultDistrict} regional saturation to rank at least 3 suitable crops.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={handleSyncFromLive}
              className="gg-btn-secondary px-3 py-2 text-xs"
            >
              Use Live ESP32 Sensors
            </button>
            <button
              type="button"
              onClick={loadRecommendations}
              className="gg-btn-primary inline-flex items-center gap-1.5 px-4 py-2 text-xs"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
              Analyze Crops
            </button>
          </div>
        </div>

        {/* Farmer Parameter Inputs Grid */}
        <div className="mt-4 grid grid-cols-2 gap-3 border-t border-[#E9E8DC] pt-4 sm:grid-cols-4 lg:grid-cols-6">
          <label className="text-[11px] font-semibold text-[#77857B]">
            Farm Location / District
            <input
              type="text"
              value={district}
              onChange={(e) => setDistrict(e.target.value)}
              placeholder="Mandya"
              className="mt-1 w-full rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-2.5 py-1.5 text-xs font-semibold text-[#17251D]"
            />
          </label>
          <label className="text-[11px] font-semibold text-[#77857B]">
            Soil Type
            <select
              value={soilType}
              onChange={(e) => setSoilType(e.target.value)}
              className="mt-1 w-full rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-2.5 py-1.5 text-xs font-semibold text-[#17251D]"
            >
              {SOIL_TYPES.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </label>
          <label className="text-[11px] font-semibold text-[#77857B]">
            Cultivation Area (Acres)
            <input
              type="number"
              min={0.1}
              max={100}
              step={0.5}
              value={areaAcres}
              onChange={(e) => setAreaAcres(Math.max(0.1, Number(e.target.value) || 1))}
              className="mt-1 w-full rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-2.5 py-1.5 font-mono text-xs font-semibold text-[#17251D]"
            />
          </label>
          <label className="text-[11px] font-semibold text-[#77857B]">
            Soil Moisture (%)
            <input
              type="number"
              value={moistureInput}
              placeholder={String(latestSensor?.soil_moisture ?? 42)}
              onChange={(e) => setMoistureInput(e.target.value)}
              className="mt-1 w-full rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-2.5 py-1.5 font-mono text-xs font-semibold text-[#17251D]"
            />
          </label>
          <label className="text-[11px] font-semibold text-[#77857B]">
            Temperature (°C)
            <input
              type="number"
              value={tempInput}
              placeholder={String(latestSensor?.temperature ?? 28.5)}
              onChange={(e) => setTempInput(e.target.value)}
              className="mt-1 w-full rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-2.5 py-1.5 font-mono text-xs font-semibold text-[#17251D]"
            />
          </label>
          <label className="text-[11px] font-semibold text-[#77857B]">
            Soil pH
            <input
              type="number"
              step={0.1}
              value={phInput}
              placeholder={String(latestSensor?.soil_ph ?? 6.5)}
              onChange={(e) => setPhInput(e.target.value)}
              className="mt-1 w-full rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-2.5 py-1.5 font-mono text-xs font-semibold text-[#17251D]"
            />
          </label>
          <label className="text-[11px] font-semibold text-[#77857B]">
            Humidity (%)
            <input
              type="number"
              value={humidityInput}
              placeholder={String(latestSensor?.humidity ?? 62)}
              onChange={(e) => setHumidityInput(e.target.value)}
              className="mt-1 w-full rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-2.5 py-1.5 font-mono text-xs font-semibold text-[#17251D]"
            />
          </label>
          <label className="text-[11px] font-semibold text-[#77857B]">
            Water Availability (%)
            <input
              type="number"
              value={waterInput}
              placeholder={String(latestSensor?.water_availability_pct ?? 78)}
              onChange={(e) => setWaterInput(e.target.value)}
              className="mt-1 w-full rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-2.5 py-1.5 font-mono text-xs font-semibold text-[#17251D]"
            />
          </label>
          <label className="text-[11px] font-semibold text-[#77857B]">
            Nitrogen N (Optional)
            <input
              type="number"
              value={nitrogenN}
              placeholder="kg/ha"
              onChange={(e) => setNitrogenN(e.target.value)}
              className="mt-1 w-full rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-2.5 py-1.5 font-mono text-xs font-semibold text-[#17251D]"
            />
          </label>
          <label className="text-[11px] font-semibold text-[#77857B]">
            Phosphorus P (Optional)
            <input
              type="number"
              value={phosphorusP}
              placeholder="kg/ha"
              onChange={(e) => setPhosphorusP(e.target.value)}
              className="mt-1 w-full rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-2.5 py-1.5 font-mono text-xs font-semibold text-[#17251D]"
            />
          </label>
          <label className="text-[11px] font-semibold text-[#77857B]">
            Potassium K (Optional)
            <input
              type="number"
              value={potassiumK}
              placeholder="kg/ha"
              onChange={(e) => setPotassiumK(e.target.value)}
              className="mt-1 w-full rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-2.5 py-1.5 font-mono text-xs font-semibold text-[#17251D]"
            />
          </label>
        </div>

        {data?.farm_conditions_used && (
          <div className="mt-3 flex flex-wrap gap-2 border-t border-[#E9E8DC] pt-3 text-xs">
            <span className="gg-badge bg-[#EAF3EC] text-[#0B3022]">
              Farmer: {farmerName}
            </span>
            <span className="gg-badge bg-[#EAF3EC] text-[#0B3022]">
              Soil: {data.farm_conditions_used.soil_type || soilType}
            </span>
            <span className="gg-badge bg-[#EAF3EC] text-[#0B3022]">
              Moisture: {data.farm_conditions_used.soil_moisture_pct}% &bull; pH:{" "}
              {data.farm_conditions_used.soil_ph}
            </span>
            {data.rotation_context?.previous_crop && (
              <span className="gg-badge bg-[#EAF3EC] text-[#0B3022]">
                Last Cycle: {data.rotation_context.previous_crop} (
                {data.rotation_context.previous_family})
              </span>
            )}
            {data.weather_context_used && (
              <span className="gg-badge bg-blue-50 text-[#2563EB]">
                Weather: {data.weather_context_used.condition} &bull; Rain{" "}
                {data.weather_context_used.rain_probability_pct}% (
                {data.weather_context_used.expected_rainfall_mm} mm) &bull; Wind{" "}
                {data.weather_context_used.wind_speed_kmh} km/h
              </span>
            )}
          </div>
        )}
      </section>

      {/* Feature #4: Market Saturation & Oversupply Warning Banner */}
      {satAlerts.length > 0 && (
        <section className="rounded-2xl border border-amber-300 bg-amber-50/90 p-4 text-xs text-amber-950 shadow-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 font-extrabold text-amber-900">
              <ShieldAlert className="h-4 w-4 text-[#F59E0B]" />
              <span>MARKET SATURATION &amp; OVERSUPPLY ALERTS ({distribution?.region_label})</span>
            </div>
            <span className="rounded-full bg-amber-200/70 px-2.5 py-0.5 font-mono text-[10px] font-bold uppercase text-amber-950">
              Threshold &gt;{distribution?.thresholds.oversupply_pct ?? 35}% Oversupply
            </span>
          </div>
          <div className="mt-2.5 grid grid-cols-1 gap-2 md:grid-cols-2">
            {satAlerts.map((al) => (
              <div
                key={al.crop_name}
                className={`flex items-start gap-2 rounded-xl border p-2.5 ${
                  al.status === "Oversaturated"
                    ? "border-red-200 bg-red-50 text-red-900"
                    : "border-amber-200 bg-white/80 text-amber-900"
                }`}
              >
                <AlertTriangle
                  className={`mt-0.5 h-4 w-4 shrink-0 ${
                    al.status === "Oversaturated" ? "text-[#EF4444]" : "text-[#F59E0B]"
                  }`}
                />
                <div>
                  <p className="font-bold">
                    {al.crop_name} — {al.share_pct}% Regional Share ({al.status})
                  </p>
                  <p className="mt-0.5 text-[11px] leading-snug">{al.message}</p>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Feature #1 & #2: Minimum 3 Ranked Crop Recommendation Cards */}
      {loading ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          {[1, 2, 3].map((i) => (
            <div key={i} className="gg-card h-72 animate-pulse p-5">
              <div className="h-5 w-40 rounded bg-[#E9E8DC]" />
              <div className="mt-4 h-24 rounded bg-[#EAF3EC]" />
              <div className="mt-4 h-10 rounded bg-[#E9E8DC]" />
            </div>
          ))}
        </div>
      ) : !data || data.recommendations.length === 0 ? (
        <div className="gg-card p-8 text-center text-sm text-[#77857B]">
          Unable to load crop recommendations. Verify the backend server is running.
        </div>
      ) : (
        <>
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <h3 className="text-sm font-extrabold text-[#17251D]">
              Top {data.recommendations.length} Recommended Crops for {data.location_note}
            </h3>
            <span className="gg-badge bg-[#EAF3EC] text-[#0B3022]">
              Showing {data.recommendations.length} ranked picks (minimum 3 guaranteed)
            </span>
          </div>

          <section className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            {data.recommendations.map((rec) => {
              const riskLevel = rec.market_risk_level || "Moderate";
              return (
                <article
                  key={rec.vegetable}
                  className={`gg-card gg-card-interactive flex flex-col justify-between p-5 ${
                    rec.is_best_recommendation
                      ? "border-2 border-[#276B4E] ring-2 ring-[#A6D65A]/40"
                      : ""
                  }`}
                >
                  <div>
                    {/* Card Header: Crop Name, Tag, Suitability Badge */}
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="flex items-center gap-2.5">
                        <span
                          className={`flex h-9 w-9 items-center justify-center rounded-xl font-mono text-sm font-extrabold ${
                            rec.is_best_recommendation
                              ? "bg-[#0B3022] text-[#A6D65A]"
                              : "bg-[#EAF3EC] text-[#276B4E]"
                          }`}
                        >
                          #{rec.rank}
                        </span>
                        <div>
                          <div className="flex flex-wrap items-center gap-1.5">
                            <h3 className="text-base font-extrabold text-[#17251D]">
                              {rec.vegetable}
                            </h3>
                            <span
                              className={`gg-badge border ${
                                rec.crop_tag === "Best Match"
                                  ? "border-[#276B4E] bg-[#A6D65A] text-[#0B3022]"
                                  : rec.crop_tag === "Rotation Pick"
                                    ? "border-[#cce2cf] bg-[#EAF3EC] text-[#0B3022]"
                                    : rec.crop_tag === "Resilient Fallback"
                                      ? "border-slate-300 bg-slate-100 text-slate-700"
                                      : "border-blue-200 bg-blue-50 text-[#2563EB]"
                              }`}
                            >
                              {rec.crop_tag === "Best Match" && <Award className="h-3 w-3" />}
                              {rec.crop_tag || "Suitable"}
                            </span>
                          </div>
                          <p className="mt-0.5 text-xs text-[#77857B]">
                            Family: {rec.plant_family || "Vegetable"} &bull; Harvest:{" "}
                            {rec.expected_harvest_period} &bull; Water:{" "}
                            {rec.water_liters_acre_day.toLocaleString()} L/ac/day
                          </p>
                        </div>
                      </div>

                      {/* Color-coded Suitability Score + Market Risk Pill */}
                      <div className="flex flex-col items-end gap-1">
                        <span
                          className={`gg-badge border font-mono text-xs font-extrabold tabular-nums ${suitabilityBadgeClasses(
                            rec.suitability_score
                          )}`}
                        >
                          Suitability: {rec.suitability_score}% ({rec.suitability_label})
                        </span>
                        <span
                          className={`gg-badge border font-semibold ${marketRiskBadgeClasses(
                            riskLevel
                          )}`}
                          title={rec.market_risk_reason}
                        >
                          Market Risk: {riskLevel}
                          {rec.regional_share_pct ? ` (${rec.regional_share_pct}% share)` : ""}
                        </span>
                      </div>
                    </div>

                    {/* Visual Suitability Progress Bar */}
                    <div className="mt-3">
                      <div className="h-2 w-full overflow-hidden rounded-full bg-[#E9E8DC]/70">
                        <div
                          className={`h-full rounded-full transition-all duration-300 ${suitabilityBarColor(
                            rec.suitability_score
                          )}`}
                          style={{ width: `${Math.min(100, Math.max(8, rec.suitability_score))}%` }}
                        />
                      </div>
                    </div>

                    {/* Rotation Hint Pill */}
                    {rec.rotation_note && (
                      <div
                        className={`mt-3 rounded-lg border px-2.5 py-1.5 text-[11px] font-medium ${
                          rec.rotation_status === "beneficial"
                            ? "border-[#cce2cf] bg-[#EAF3EC]/70 text-[#0B3022]"
                            : rec.rotation_status === "caution"
                              ? "border-amber-200 bg-amber-50 text-amber-900"
                              : "border-[#E9E8DC] bg-[#F7F8F5] text-[#77857B]"
                        }`}
                      >
                        <strong>Crop Rotation:</strong> {rec.rotation_note}
                      </div>
                    )}

                    {/* Economics + Live Market Breakdown Grid */}
                    <div className="mt-3 grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                      <div className="rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] p-2.5">
                        <span className="block text-[10px] font-semibold uppercase text-[#77857B]">
                          Modal Rate
                        </span>
                        <strong className="font-mono text-xs font-extrabold text-[#17251D] tabular-nums">
                          {rec.price_per_kg !== null
                            ? `₹${rec.price_per_kg.toFixed(2)}/kg`
                            : "Unavailable"}
                        </strong>
                        <span className="block truncate text-[10px] text-[#77857B]">
                          {rec.current_modal_price !== null
                            ? `₹${rec.current_modal_price.toLocaleString()}/qtl`
                            : "No API rate"}
                        </span>
                      </div>

                      <div className="rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] p-2.5">
                        <span className="block text-[10px] font-semibold uppercase text-[#77857B]">
                          Est. Cost
                        </span>
                        <strong className="font-mono text-xs font-extrabold text-[#17251D] tabular-nums">
                          ₹{rec.estimated_cultivation_cost_inr.toLocaleString()}
                        </strong>
                        <span className="block text-[10px] text-[#77857B]">
                          {rec.cultivation_area_acres ?? areaAcres} ac (est.)
                        </span>
                      </div>

                      <div className="rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] p-2.5">
                        <span className="block text-[10px] font-semibold uppercase text-[#77857B]">
                          Est. Revenue
                        </span>
                        <strong className="font-mono text-xs font-extrabold text-[#17251D] tabular-nums">
                          {rec.estimated_revenue_inr !== null
                            ? `₹${rec.estimated_revenue_inr.toLocaleString()}`
                            : "Unavailable"}
                        </strong>
                        <span className="block truncate text-[10px] text-[#77857B]">
                          Yield: {rec.expected_yield_label}
                        </span>
                      </div>

                      <div className="rounded-xl border border-[#E9E8DC] bg-[#EAF3EC] p-2.5">
                        <span className="block text-[10px] font-semibold uppercase text-[#0B3022]">
                          Est. Profit
                        </span>
                        <strong className="font-mono text-xs font-extrabold text-[#0B3022] tabular-nums">
                          {rec.estimated_profit_inr !== null
                            ? `₹${rec.estimated_profit_inr.toLocaleString()}`
                            : "Unavailable"}
                        </strong>
                        <span className="block truncate text-[10px] text-[#276B4E]">
                          Risk: {riskLevel}
                        </span>
                      </div>
                    </div>

                    {/* Explanation */}
                    <p className="mt-3 text-xs leading-relaxed text-[#77857B]">{rec.explanation}</p>
                  </div>

                  {/* Footer Market Reference & View Analysis CTA */}
                  <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-[#E9E8DC] pt-3 text-xs">
                    <span className="text-[#77857B]">
                      Market: <strong className="text-[#17251D]">{rec.market_name}</strong>{" "}
                      {rec.reporting_date ? `(${rec.reporting_date})` : ""}
                    </span>

                    <button
                      type="button"
                      onClick={() => setSelectedDetail(rec)}
                      className="gg-btn-secondary inline-flex items-center gap-1.5 px-3 py-1.5 text-xs"
                    >
                      <TrendingUp className="h-3.5 w-3.5" />
                      View Analysis
                    </button>
                  </div>
                </article>
              );
            })}
          </section>
        </>
      )}

      {/* Feature #3: Regional Crop Distribution Tracker */}
      {distribution && distribution.distribution.length > 0 && (
        <section className="gg-card p-5">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E9E8DC] pb-3.5">
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#EAF3EC] text-[#276B4E]">
                <Users className="h-4 w-4" />
              </div>
              <div>
                <h3 className="text-base font-extrabold text-[#17251D]">
                  Regional Crop Distribution Tracker — {distribution.region_label}
                </h3>
                <p className="text-xs text-[#77857B]">
                  Tracking {distribution.total_registered_farmers} registered farmers to detect oversupply before planting ({distribution.thresholds.oversupply_pct}% oversaturation cap)
                </p>
              </div>
            </div>
            <span className="gg-badge bg-[#F7F8F5] border border-[#E9E8DC] text-[#77857B]">
              {distribution.distribution.length} Cultivated Crops
            </span>
          </div>

          <div className="mt-4 grid grid-cols-1 gap-5 lg:grid-cols-12">
            {/* Horizontal Bar Chart */}
            <div className="h-64 w-full lg:col-span-6">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={distribution.distribution}
                  layout="vertical"
                  margin={{ top: 6, right: 24, left: 20, bottom: 4 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#E9E8DC" horizontal={false} />
                  <XAxis
                    type="number"
                    domain={[0, 60]}
                    unit="%"
                    tick={{ fontSize: 11, fill: "#77857B" }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <YAxis
                    type="category"
                    dataKey="crop_name"
                    width={95}
                    tick={{ fontSize: 11, fill: "#17251D", fontWeight: 600 }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <Tooltip
                    formatter={(val) => [`${val}% share`, "Cultivation Share"]}
                    contentStyle={{ borderRadius: "10px", fontSize: "12px" }}
                  />
                  <Bar dataKey="share_pct" radius={[0, 6, 6, 0]}>
                    {distribution.distribution.map((entry) => (
                      <Cell
                        key={entry.crop_name}
                        fill={
                          entry.status === "Oversaturated"
                            ? "#EF4444"
                            : entry.status === "Trending"
                              ? "#F59E0B"
                              : "#276B4E"
                        }
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>

            {/* Breakdown Table */}
            <div className="overflow-x-auto lg:col-span-6">
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-[#E9E8DC] text-[11px] font-semibold uppercase text-[#77857B]">
                    <th className="py-2 pr-3">Crop Name</th>
                    <th className="py-2 pr-3">Registered Farmers</th>
                    <th className="py-2 pr-3">% Share</th>
                    <th className="py-2">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E9E8DC]/60">
                  {distribution.distribution.map((item) => (
                    <tr key={item.crop_name}>
                      <td className="py-2.5 pr-3 font-bold text-[#17251D]">{item.crop_name}</td>
                      <td className="py-2.5 pr-3 font-mono tabular-nums">
                        {item.registered_farmers}
                      </td>
                      <td className="py-2.5 pr-3 font-mono font-semibold tabular-nums">
                        {item.share_pct}%
                      </td>
                      <td className="py-2.5">
                        <span
                          className={`gg-badge border ${
                            item.status === "Oversaturated"
                              ? "border-red-200 bg-red-50 text-[#EF4444]"
                              : item.status === "Trending"
                                ? "border-amber-200 bg-amber-50 text-amber-800"
                                : "border-[#cce2cf] bg-[#EAF3EC] text-[#0B3022]"
                          }`}
                        >
                          {item.status}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </section>
      )}

      {/* Feature #5: Historical Crop Rotation System */}
      <section className="gg-card p-5">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E9E8DC] pb-3.5">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#EAF3EC] text-[#276B4E]">
              <History className="h-4 w-4" />
            </div>
            <div>
              <h3 className="text-base font-extrabold text-[#17251D]">
                Previous Crop History &amp; Rotation Hygiene ({farmerName} &bull; {farmName})
              </h3>
              <p className="text-xs text-[#77857B]">
                Logging past harvests automatically boosts nitrogen-replenishing / non-host rotation picks and flags mono-cropping risks
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={() => setShowRotForm((s) => !s)}
            className="gg-btn-primary inline-flex items-center gap-1.5 px-3.5 py-2 text-xs"
          >
            <Plus className="h-3.5 w-3.5" />
            {showRotForm ? "Close Entry Form" : "Log Past Crop"}
          </button>
        </div>

        {showRotForm && (
          <form
            onSubmit={handleAddRotation}
            className="mt-4 grid grid-cols-1 gap-3 rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] p-4 sm:grid-cols-3 lg:grid-cols-6"
          >
            <label className="text-[11px] font-semibold text-[#77857B]">
              Crop Name
              <select
                value={rotCrop}
                onChange={(e) => setRotCrop(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[#E9E8DC] bg-white px-2.5 py-1.5 text-xs font-semibold text-[#17251D]"
              >
                {CROP_CHOICES.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </label>
            <label className="text-[11px] font-semibold text-[#77857B]">
              Season
              <select
                value={rotSeason}
                onChange={(e) => setRotSeason(e.target.value as "Kharif" | "Rabi" | "Zaid")}
                className="mt-1 w-full rounded-lg border border-[#E9E8DC] bg-white px-2.5 py-1.5 text-xs font-semibold text-[#17251D]"
              >
                <option value="Kharif">Kharif</option>
                <option value="Rabi">Rabi</option>
                <option value="Zaid">Zaid</option>
              </select>
            </label>
            <label className="text-[11px] font-semibold text-[#77857B]">
              Year
              <input
                type="number"
                min={2015}
                max={2035}
                value={rotYear}
                onChange={(e) => setRotYear(Number(e.target.value) || 2026)}
                className="mt-1 w-full rounded-lg border border-[#E9E8DC] bg-white px-2.5 py-1.5 font-mono text-xs text-[#17251D]"
              />
            </label>
            <label className="text-[11px] font-semibold text-[#77857B]">
              Start Date
              <input
                type="date"
                required
                value={rotStart}
                onChange={(e) => setRotStart(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[#E9E8DC] bg-white px-2.5 py-1.5 text-xs text-[#17251D]"
              />
            </label>
            <label className="text-[11px] font-semibold text-[#77857B]">
              End Date
              <input
                type="date"
                required
                value={rotEnd}
                onChange={(e) => setRotEnd(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[#E9E8DC] bg-white px-2.5 py-1.5 text-xs text-[#17251D]"
              />
            </label>
            <div className="flex items-end">
              <button
                type="submit"
                disabled={savingRot}
                className="gg-btn-primary w-full px-3 py-1.5 text-xs"
              >
                {savingRot ? "Saving..." : "Save Rotation Entry"}
              </button>
            </div>
            <label className="text-[11px] font-semibold text-[#77857B] sm:col-span-3 lg:col-span-6">
              Yield &amp; Soil Outcome Notes
              <input
                type="text"
                value={rotNotes}
                onChange={(e) => setRotNotes(e.target.value)}
                placeholder="e.g., 11.2 t/acre marketable grade, light leaf spot late stage"
                className="mt-1 w-full rounded-lg border border-[#E9E8DC] bg-white px-3 py-1.5 text-xs text-[#17251D]"
              />
            </label>
          </form>
        )}

        {rotations.length === 0 ? (
          <p className="py-8 text-center text-xs text-[#77857B]">
            No past crop cycles recorded yet. Click &quot;Log Past Crop&quot; to activate automated family-rotation scoring.
          </p>
        ) : (
          <div className="mt-4 overflow-x-auto">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-[#E9E8DC] text-[11px] font-semibold uppercase text-[#77857B]">
                  <th className="py-2 pr-4">Cycle</th>
                  <th className="py-2 pr-4">Crop Grown</th>
                  <th className="py-2 pr-4">Plant Family</th>
                  <th className="py-2 pr-4">Plot / Date Range</th>
                  <th className="py-2 pr-4">Yield Notes</th>
                  <th className="py-2 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E9E8DC]/60">
                {rotations.map((r, idx) => (
                  <tr key={r.id}>
                    <td className="py-2.5 pr-4 font-semibold text-[#0B3022]">
                      {r.season} {r.year}
                      {idx === 0 && (
                        <span className="ml-1.5 rounded bg-[#EAF3EC] px-1.5 py-0.5 text-[10px] font-bold text-[#276B4E]">
                          Latest
                        </span>
                      )}
                    </td>
                    <td className="py-2.5 pr-4 font-extrabold text-[#17251D]">{r.crop_name}</td>
                    <td className="py-2.5 pr-4 text-[#77857B]">{r.plant_family}</td>
                    <td className="py-2.5 pr-4 font-mono text-[11px] text-[#77857B]">
                      {r.start_date} &rarr; {r.end_date}
                    </td>
                    <td className="py-2.5 pr-4 text-[#77857B]">{r.yield_notes || "Logged harvest"}</td>
                    <td className="py-2.5 text-right">
                      <button
                        type="button"
                        onClick={() => handleDeleteRotation(r.id)}
                        className="rounded-lg p-1.5 text-red-500 hover:bg-red-50"
                        title="Delete past crop record"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {data?.economics_disclaimer && (
        <p className="flex items-center gap-1.5 text-[11px] text-[#77857B]">
          <Info className="h-3.5 w-3.5 shrink-0 text-[#276B4E]" />
          {data.economics_disclaimer}
        </p>
      )}

      {/* View Analysis Detail Modal */}
      {selectedDetail && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-[#0B3022]/55 p-4 backdrop-blur-xs"
          onClick={() => setSelectedDetail(null)}
        >
          <div
            className="gg-card max-h-[88vh] w-full max-w-xl overflow-y-auto p-6"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-3 border-b border-[#E9E8DC] pb-3">
              <div>
                <h3 className="text-lg font-extrabold text-[#17251D]">
                  {selectedDetail.vegetable} — Complete Agronomy &amp; Economic Analysis
                </h3>
                <p className="text-xs text-[#77857B]">
                  ML Confidence: {selectedDetail.ml_confidence_pct}% &bull; Suitability:{" "}
                  {selectedDetail.suitability_score}% ({selectedDetail.suitability_label}) &bull;{" "}
                  Market Risk: {selectedDetail.market_risk_level || "Moderate"}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedDetail(null)}
                className="rounded-lg p-1 text-[#77857B] hover:bg-[#F7F8F5]"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="mt-4 space-y-4 text-xs">
              <div className="rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] p-3.5">
                <p className="font-bold text-[#17251D]">Decision Reasoning &amp; Rotation Check</p>
                <p className="mt-1 leading-relaxed text-[#77857B]">{selectedDetail.explanation}</p>
                {selectedDetail.market_risk_reason && (
                  <p className="mt-1.5 text-[11px] font-semibold text-amber-800">
                    Market Risk Context: {selectedDetail.market_risk_reason}
                  </p>
                )}
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div className="rounded-xl border border-[#E9E8DC] p-3">
                  <p className="font-semibold text-[#77857B]">Live Market Reference</p>
                  <p className="mt-1 font-bold text-[#17251D]">{selectedDetail.market_name}</p>
                  <p className="font-mono text-[#276B4E]">
                    {selectedDetail.price_per_kg !== null
                      ? `₹${selectedDetail.price_per_kg.toFixed(2)}/kg (₹${selectedDetail.current_modal_price}/qtl)`
                      : "Unavailable from API"}
                  </p>
                  <p className="mt-0.5 text-[11px] text-[#77857B]">
                    Date: {selectedDetail.reporting_date || "N/A"} &bull; Trend:{" "}
                    {selectedDetail.historical_price_trend}
                  </p>
                </div>

                <div className="rounded-xl border border-[#E9E8DC] p-3">
                  <p className="font-semibold text-[#77857B]">Water &amp; NPK Requirements</p>
                  <p className="mt-1 flex items-center gap-1 font-bold text-[#17251D]">
                    <Droplets className="h-3.5 w-3.5 text-[#276B4E]" />
                    {selectedDetail.water_liters_acre_day.toLocaleString()} L/acre/day
                  </p>
                  <p className="mt-1 font-mono text-[#276B4E]">
                    Target N:P:K {selectedDetail.target_npk_kg_ha.n}:
                    {selectedDetail.target_npk_kg_ha.p}:{selectedDetail.target_npk_kg_ha.k} kg/ha
                  </p>
                  <p className="mt-0.5 text-[11px] text-amber-700">
                    {selectedDetail.measured_soil_nutrients_status}
                  </p>
                </div>
              </div>

              <div className="rounded-xl border border-[#E9E8DC] bg-[#EAF3EC] p-3.5 text-[#0B3022]">
                <p className="flex items-center gap-1.5 font-bold">
                  <CheckCircle2 className="h-4 w-4 text-[#276B4E]" />
                  Area-Scaled Profit Projection (Est.)
                </p>
                <p className="mt-1 font-mono">
                  Yield ({(selectedDetail.estimated_total_yield_kg ?? selectedDetail.expected_yield_kg_acre).toLocaleString()} kg) &times;{" "}
                  {selectedDetail.price_per_kg !== null ? `₹${selectedDetail.price_per_kg}/kg` : "Price N/A"} &minus; Cost (₹
                  {selectedDetail.estimated_cultivation_cost_inr.toLocaleString()}) ={" "}
                  <strong>
                    {selectedDetail.estimated_profit_inr !== null
                      ? `₹${selectedDetail.estimated_profit_inr.toLocaleString()}`
                      : "Unavailable"}
                  </strong>
                </p>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
