import { useEffect, useState } from "react";
import { Layout } from "./components/Layout";
import { api, getAuthToken, setAuthToken } from "./lib/api";
import { AgenticAssistantPage } from "./pages/AgenticAssistantPage";
import { AlertsPage } from "./pages/AlertsPage";
import { AuthPage } from "./pages/AuthPage";
import { CropRecommendationPage } from "./pages/CropRecommendationPage";
import { DashboardPage } from "./pages/DashboardPage";
import { FertilizerManagementPage } from "./pages/FertilizerManagementPage";
import { ReportsAnalyticsPage } from "./pages/ReportsAnalyticsPage";
import { SensorMonitoringPage } from "./pages/SensorMonitoringPage";
import { SettingsPage } from "./pages/SettingsPage";
import { SmartIrrigationPage } from "./pages/SmartIrrigationPage";
import { WeatherMonitoringPage } from "./pages/WeatherMonitoringPage";
import type { Farm, PageKey, User } from "./types/agri";

export function App() {
  const [user, setUser] = useState<User | null>(null);
  const [booting, setBooting] = useState(true);
  const [farms, setFarms] = useState<Farm[]>([]);
  const [selectedFarmId, setSelectedFarmId] = useState<number | null>(null);
  const [activePage, setActivePage] = useState<PageKey>("dashboard");
  const [unreadAlerts, setUnreadAlerts] = useState(0);
  const [ollamaOnline, setOllamaOnline] = useState(false);

  const loadWorkspace = async () => {
    const farmList = await api.listFarms();
    setFarms(farmList);
    if (farmList.length > 0) {
      const targetId =
        selectedFarmId && farmList.some((f) => f.id === selectedFarmId)
          ? selectedFarmId
          : farmList[0].id;
      setSelectedFarmId(targetId);

      const alerts = await api.getAlerts(targetId).catch(() => []);
      setUnreadAlerts(alerts.filter((a) => !a.is_acknowledged).length);
    }
    const agentStatus = await api.getAgentStatus().catch(() => ({ ollama_online: false }));
    setOllamaOnline(Boolean(agentStatus.ollama_online));
  };

  useEffect(() => {
    const token = getAuthToken();
    if (!token) {
      setBooting(false);
      return;
    }
    api
      .me()
      .then(async (u) => {
        setUser(u);
        await loadWorkspace();
      })
      .catch(() => {
        setAuthToken(null);
      })
      .finally(() => setBooting(false));
  }, []);

  const handleAuthenticated = async (loggedInUser: User) => {
    setUser(loggedInUser);
    await loadWorkspace();
  };

  const handleLogout = () => {
    setAuthToken(null);
    setUser(null);
    setFarms([]);
    setSelectedFarmId(null);
  };

  if (booting) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#F4FAF5] text-emerald-900 font-semibold">
        Initializing AgriAgent AI Platform...
      </div>
    );
  }

  if (!user) {
    return <AuthPage onAuthenticated={handleAuthenticated} />;
  }

  const selectedFarm = farms.find((f) => f.id === selectedFarmId) || farms[0] || null;

  const handleSelectFarm = async (id: number) => {
    setSelectedFarmId(id);
    const alerts = await api.getAlerts(id).catch(() => []);
    setUnreadAlerts(alerts.filter((a) => !a.is_acknowledged).length);
  };

  return (
    <Layout
      activePage={activePage}
      onNavigate={setActivePage}
      user={user}
      farms={farms}
      selectedFarm={selectedFarm}
      onSelectFarm={handleSelectFarm}
      unreadAlertCount={unreadAlerts}
      ollamaOnline={ollamaOnline}
      onLogout={handleLogout}
    >
      {!selectedFarm ? (
        <div className="agri-card p-6 text-sm text-slate-600">Loading farm workspace...</div>
      ) : (
        <>
          {activePage === "dashboard" && (
            <DashboardPage farmId={selectedFarm.id} onNavigate={setActivePage} />
          )}
          {activePage === "sensors" && (
            <SensorMonitoringPage farm={selectedFarm} onFarmUpdated={loadWorkspace} />
          )}
          {activePage === "crops" && <CropRecommendationPage farm={selectedFarm} />}
          {activePage === "agent" && (
            <AgenticAssistantPage farm={selectedFarm} ollamaOnline={ollamaOnline} />
          )}
          {activePage === "irrigation" && (
            <SmartIrrigationPage farm={selectedFarm} onFarmUpdated={loadWorkspace} />
          )}
          {activePage === "fertilizer" && <FertilizerManagementPage farm={selectedFarm} />}
          {activePage === "weather" && <WeatherMonitoringPage farm={selectedFarm} />}
          {activePage === "alerts" && (
            <AlertsPage farm={selectedFarm} onAlertsChanged={loadWorkspace} />
          )}
          {activePage === "reports" && <ReportsAnalyticsPage farm={selectedFarm} />}
          {activePage === "settings" && (
            <SettingsPage
              farm={selectedFarm}
              onFarmUpdated={loadWorkspace}
              onSelectFarm={handleSelectFarm}
            />
          )}
        </>
      )}
    </Layout>
  );
}

export default App;
