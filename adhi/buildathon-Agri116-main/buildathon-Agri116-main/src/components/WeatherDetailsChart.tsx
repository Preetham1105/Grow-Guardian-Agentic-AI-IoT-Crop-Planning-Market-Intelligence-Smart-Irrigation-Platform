import {
  Area,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

export interface TelemetryChartPoint {
  time: string;
  temperature: number;
  humidity: number;
  soil_moisture: number;
}

export default function WeatherDetailsChart({
  data = [],
}: {
  data?: TelemetryChartPoint[];
}) {
  return (
    <div className="w-full h-[320px] mt-2 p-3 rounded-2xl bg-[#FCFCF8] border border-[#E8E4D5]">
      {data.length === 0 ? (
        <div className="h-full flex items-center justify-center text-xs text-muted-foreground">
          Waiting for sensor telemetry history...
        </div>
      ) : (
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={data} margin={{ top: 10, right: 20, bottom: 5, left: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#E8E4D5" vertical={false} />
            <XAxis dataKey="time" stroke="#66756A" fontSize={11} />
            <YAxis stroke="#66756A" fontSize={11} />
            <Tooltip />
            <Legend />
            <Area
              type="monotone"
              dataKey="soil_moisture"
              name="Soil Moisture (%)"
              fill="#DCE9D8"
              stroke="#2F6B4F"
              strokeWidth={2}
            />
            <Line
              type="monotone"
              dataKey="temperature"
              name="Temperature (°C)"
              stroke="#D97706"
              strokeWidth={2}
              dot={false}
            />
            <Line
              type="monotone"
              dataKey="humidity"
              name="Humidity (%)"
              stroke="#2563EB"
              strokeWidth={2}
              dot={false}
            />
          </ComposedChart>
        </ResponsiveContainer>
      )}
    </div>
  );
}
