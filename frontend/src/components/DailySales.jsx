import React from "react";
import { Banknote, BookOpen, IndianRupee, QrCode, TrendingUp } from "lucide-react";

export default function DailySales({ sales, summary }) {
  const cards = [
    {
      label: "Total Revenue",
      value: summary.total || 0,
      icon: TrendingUp,
      bg: "bg-slate-900 text-white",
      sub: `${sales.length} bills`,
    },
    {
      label: "UPI Payments",
      value: summary.upi || 0,
      icon: QrCode,
      bg: "bg-emerald-50 text-emerald-900 border border-emerald-200",
      sub: "Digital QR",
    },
    {
      label: "Cash Collected",
      value: summary.cash || 0,
      icon: Banknote,
      bg: "bg-sky-50 text-sky-900 border border-sky-200",
      sub: "Counter cash",
    },
    {
      label: "Khata Credit",
      value: summary.khata || 0,
      icon: BookOpen,
      bg: "bg-amber-50 text-amber-900 border border-amber-200",
      sub: "Added to ledger",
    },
  ];

  const badgeClass = (pm) => {
    if (pm === "upi") return "bg-emerald-100 text-emerald-800";
    if (pm === "cash") return "bg-sky-100 text-sky-800";
    return "bg-amber-100 text-amber-800";
  };

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        {cards.map((c) => {
          const Icon = c.icon;
          return (
            <div key={c.label} className={`rounded-2xl p-4 shadow-sm ${c.bg}`}>
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold uppercase opacity-75">{c.label}</span>
                <Icon className="w-4 h-4 opacity-75" />
              </div>
              <div className="text-2xl sm:text-3xl font-black mt-1.5 flex items-center">
                <IndianRupee className="w-5 h-5 mr-0.5" />
                {Number(c.value).toFixed(2)}
              </div>
              <div className="text-xs opacity-70 mt-1">{c.sub}</div>
            </div>
          );
        })}
      </div>

      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-4 py-3.5 border-b border-slate-200 flex items-center justify-between">
          <h2 className="font-bold text-lg text-slate-900">Completed Bills</h2>
          <span className="text-xs font-semibold text-slate-500">{sales.length} records</span>
        </div>

        {sales.length === 0 ? (
          <div className="p-10 text-center text-slate-400">No sales recorded yet.</div>
        ) : (
          <div className="divide-y divide-slate-100">
            {sales.map((sale) => (
              <div
                key={sale.id}
                className="px-4 py-3.5 flex flex-wrap sm:flex-nowrap items-center justify-between gap-3 hover:bg-slate-50"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <span className="font-extrabold text-slate-900">Bill #{sale.id}</span>
                    <span
                      className={`text-[11px] font-bold uppercase px-2 py-0.5 rounded-full ${badgeClass(
                        sale.payment_method
                      )}`}
                    >
                      {sale.payment_method}
                    </span>
                    {sale.customer_name && (
                      <span className="text-xs font-semibold text-amber-800 bg-amber-50 px-2 py-0.5 rounded-full">
                        {sale.customer_name}
                      </span>
                    )}
                  </div>
                  <div className="text-xs text-slate-600 mt-1">
                    {(sale.items || [])
                      .map((it) => `${it.name} (${it.qty} ${it.unit})`)
                      .join(", ")}
                  </div>
                  <div className="text-[11px] text-slate-400 mt-0.5">
                    {new Date(sale.created_at).toLocaleString()}
                  </div>
                </div>

                <div className="text-right">
                  <div className="font-black text-lg text-slate-900">
                    ₹{Number(sale.total_amount).toFixed(2)}
                  </div>
                  <div className="text-[11px] font-semibold uppercase text-slate-500">
                    {sale.status}
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
