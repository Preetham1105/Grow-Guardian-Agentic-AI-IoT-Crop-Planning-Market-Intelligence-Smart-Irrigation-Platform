import { useEffect, useState } from "react";
import { onAuthStateChanged, signOut } from "firebase/auth";
import { Layout } from "./components/Layout";
import { api } from "./lib/api";
import { auth } from "./lib/firebase";
import { AlertsPage } from "./pages/AlertsPage";
import { AssistantPage } from "./pages/AssistantPage";
import { AuthPage } from "./pages/AuthPage";
import { CropRecommendationPage } from "./pages/CropRecommendationPage";
import { DashboardPage } from "./pages/DashboardPage";
import { MarketPricesPage } from "./pages/MarketPricesPage";
import { PriceAnalyticsPage } from "./pages/PriceAnalyticsPage";
import { PumpControlPage } from "./pages/PumpControlPage";
import { ReportsPage } from "./pages/ReportsPage";
import { ResourceOptimizationPage } from "./pages/ResourceOptimizationPage";
import { SensorMonitoringPage } from "./pages/SensorMonitoringPage";
import { SettingsPage } from "./pages/SettingsPage";
import type { AuthSession, PageKey } from "./types/growGuardian";

const SESSION_KEY = "grow_guardian_session";

export function App() {
  const [session, setSession] = useState<AuthSession | null>(() => {
    const saved = localStorage.getItem(SESSION_KEY);
    if (!saved) return null;
    try {
      return JSON.parse(saved) as AuthSession;
    } catch {
      return null;
    }
  });
  const [activePage, setActivePage] = useState<PageKey>("dashboard");
  const [unreadAlerts, setUnreadAlerts] = useState(0);
  const [simEnabled, setSimEnabled] = useState(true);
  const [ollamaOnline, setOllamaOnline] = useState(false);

  const syncHeaderStatus = async () => {
    try {
      const [alertsRes, settingsRes, astRes] = await Promise.all([
        api.getAlerts(),
        api.getSettings(),
        api.getAssistantStatus(),
      ]);
      setUnreadAlerts(alertsRes.alerts.filter((a) => !a.is_acknowledged).length);
      setSimEnabled(settingsRes.farm.simulation_enabled);
      setOllamaOnline(astRes.ollama_online);
    } catch {
      // ignore background status fetch errors
    }
  };

  useEffect(() => {
    const unsub = onAuthStateChanged(auth, (fbUser) => {
      if (fbUser) {
        const next: AuthSession = {
          uid: fbUser.uid,
          email: fbUser.email || "farmer@growguardian.io",
          displayName: fbUser.displayName || "Grow Guardian Farmer",
          mode: "firebase",
        };
        setSession(next);
        localStorage.setItem(SESSION_KEY, JSON.stringify(next));
      }
    });
    return () => unsub();
  }, []);

  useEffect(() => {
    if (session) {
      syncHeaderStatus();
    }
  }, [session]);

  const handleAuthenticated = (nextSession: AuthSession) => {
    setSession(nextSession);
    localStorage.setItem(SESSION_KEY, JSON.stringify(nextSession));
  };

  const handleLogout = async () => {
    try {
      await signOut(auth);
    } catch {
      // ignore offline
    }
    localStorage.removeItem(SESSION_KEY);
    setSession(null);
  };

  if (!session) {
    return <AuthPage onAuthenticated={handleAuthenticated} />;
  }

  return (
    <Layout
      activePage={activePage}
      onNavigate={setActivePage}
      session={session}
      unreadAlerts={unreadAlerts}
      simulationEnabled={simEnabled}
      ollamaOnline={ollamaOnline}
      onLogout={handleLogout}
    >
      {activePage === "dashboard" && <DashboardPage onNavigate={setActivePage} />}
      {activePage === "sensors" && <SensorMonitoringPage onFarmChanged={syncHeaderStatus} />}
      {activePage === "pump" && <PumpControlPage operatorEmail={session.email} />}
      {activePage === "market" && <MarketPricesPage />}
      {activePage === "analytics" && <PriceAnalyticsPage />}
      {activePage === "crops" && <CropRecommendationPage />}
      {activePage === "assistant" && <AssistantPage ollamaOnline={ollamaOnline} />}
      {activePage === "resources" && <ResourceOptimizationPage />}
      {activePage === "alerts" && <AlertsPage onAlertsChanged={syncHeaderStatus} />}
      {activePage === "reports" && <ReportsPage />}
      {activePage === "settings" && <SettingsPage onSettingsSaved={syncHeaderStatus} />}
    </Layout>
  );
}

export default App;
