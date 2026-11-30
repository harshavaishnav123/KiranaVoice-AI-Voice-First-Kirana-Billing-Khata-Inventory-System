import React, { useCallback, useEffect, useState } from "react";
import { BarChart3, BookOpen, Cpu, ShoppingCart, Tag } from "lucide-react";
import { apiRequest } from "./api";
import CustomerMode from "./components/CustomerMode";
import ModifyPrices from "./components/ModifyPrices";
import KhataBook from "./components/KhataBook";
import DailySales from "./components/DailySales";

const TABS = [
  { id: "customer", label: "Customer Mode", icon: ShoppingCart },
  { id: "prices", label: "Modify Prices", icon: Tag },
  { id: "khata", label: "Khata Book", icon: BookOpen },
  { id: "sales", label: "Daily Sales", icon: BarChart3 },
];

export default function App() {
  const [activeTab, setActiveTab] = useState("customer");
  const [ttsEnabled, setTtsEnabled] = useState(true);
  const [health, setHealth] = useState(null);
  const [inventory, setInventory] = useState([]);
  const [customers, setCustomers] = useState([]);
  const [salesData, setSalesData] = useState({ sales: [], summary: {} });
  const [focusedCustomerId, setFocusedCustomerId] = useState(null);

  const loadAll = useCallback(async () => {
    try {
      const [h, inv, cust, sales] = await Promise.all([
        apiRequest("/api/health"),
        apiRequest("/api/inventory"),
        apiRequest("/api/khata/customers"),
        apiRequest("/api/sales"),
      ]);
      setHealth(h);
      setInventory(inv.items || []);
      setCustomers(cust.customers || []);
      setSalesData({ sales: sales.sales || [], summary: sales.summary || {} });
    } catch (err) {
      console.error("Failed to load initial data:", err);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const refreshInventory = async () => {
    const inv = await apiRequest("/api/inventory");
    setInventory(inv.items || []);
  };

  const refreshCustomers = async () => {
    const cust = await apiRequest("/api/khata/customers");
    setCustomers(cust.customers || []);
  };

  const refreshSalesAndCustomers = async () => {
    const [cust, sales] = await Promise.all([
      apiRequest("/api/khata/customers"),
      apiRequest("/api/sales"),
    ]);
    setCustomers(cust.customers || []);
    setSalesData({ sales: sales.sales || [], summary: sales.summary || {} });
  };

  const handleNavigateToKhata = (customerId) => {
    setFocusedCustomerId(customerId);
    setActiveTab("khata");
  };

  return (
    <div className="min-h-screen flex flex-col bg-slate-100">
      {/* Top Navigation Bar */}
      <header className="bg-slate-950 text-white sticky top-0 z-30 shadow-md">
        <div className="max-w-7xl mx-auto px-4 py-3 flex flex-col md:flex-row md:items-center md:justify-between gap-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <div className="w-9 h-9 rounded-xl bg-emerald-500 flex items-center justify-center font-black text-slate-950 text-lg">
                K
              </div>
              <div>
                <h1 className="font-black text-lg leading-tight tracking-tight">
                  KiranaVoice <span className="text-emerald-400">AI</span>
                </h1>
                <p className="text-[11px] text-slate-400">
                  Voice-First Billing, Khata & Inventory
                </p>
              </div>
            </div>

            {/* Status Badges (mobile compact) */}
            {health && (
              <div className="flex md:hidden items-center gap-1.5">
                <span
                  className={`text-[10px] px-2 py-0.5 rounded-full font-semibold ${
                    health.ollama?.connected
                      ? "bg-emerald-500/20 text-emerald-300"
                      : "bg-amber-500/20 text-amber-300"
                  }`}
                >
                  {health.ollama?.connected ? "Ollama" : "Local Fallback"}
                </span>
              </div>
            )}
          </div>

          {/* Mode Switcher */}
          <nav className="flex items-center gap-1.5 overflow-x-auto pb-1 md:pb-0">
            {TABS.map((tab) => {
              const Icon = tab.icon;
              const active = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setActiveTab(tab.id)}
                  className={`flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-sm font-bold whitespace-nowrap transition-colors ${
                    active
                      ? "bg-emerald-500 text-slate-950 shadow-sm"
                      : "bg-slate-900 text-slate-300 hover:bg-slate-800 hover:text-white"
                  }`}
                >
                  <Icon className="w-4 h-4" />
                  <span>{tab.label}</span>
                </button>
              );
            })}
          </nav>

          {/* Desktop AI Status Badges */}
          {health && (
            <div className="hidden lg:flex items-center gap-2 text-[11px]">
              <span
                className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full font-semibold ${
                  health.ollama?.connected
                    ? "bg-emerald-500/20 text-emerald-300"
                    : "bg-amber-500/20 text-amber-300"
                }`}
              >
                <Cpu className="w-3 h-3" />
                {health.ollama?.badge}
              </span>
              <span className="px-2.5 py-1 rounded-full bg-slate-800 text-slate-300 font-semibold">
                {health.translation?.badge}
              </span>
            </div>
          )}
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-3 sm:px-4 py-4 sm:py-6">
        {activeTab === "customer" && (
          <CustomerMode
            customers={customers}
            ttsEnabled={ttsEnabled}
            onToggleTts={() => setTtsEnabled((v) => !v)}
            onNavigateToKhata={handleNavigateToKhata}
            onSaleCompleted={refreshSalesAndCustomers}
          />
        )}

        {activeTab === "prices" && (
          <ModifyPrices
            inventory={inventory}
            onRefreshInventory={refreshInventory}
            ttsEnabled={ttsEnabled}
            onToggleTts={() => setTtsEnabled((v) => !v)}
          />
        )}

        {activeTab === "khata" && (
          <KhataBook
            customers={customers}
            focusedCustomerId={focusedCustomerId}
            onSelectCustomer={setFocusedCustomerId}
            onRefreshCustomers={refreshCustomers}
          />
        )}

        {activeTab === "sales" && (
          <DailySales sales={salesData.sales} summary={salesData.summary} />
        )}
      </main>
    </div>
  );
}
