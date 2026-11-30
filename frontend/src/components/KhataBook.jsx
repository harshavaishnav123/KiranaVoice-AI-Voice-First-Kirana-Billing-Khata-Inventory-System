import React, { useEffect, useState } from "react";
import { ArrowDownLeft, ArrowUpRight, BookOpen, IndianRupee, Phone, UserPlus } from "lucide-react";
import { apiRequest } from "../api";

export default function KhataBook({
  customers,
  focusedCustomerId,
  onSelectCustomer,
  onRefreshCustomers,
}) {
  const [selectedId, setSelectedId] = useState(focusedCustomerId || customers[0]?.id || null);
  const [transactions, setTransactions] = useState([]);
  const [activeCustomer, setActiveCustomer] = useState(null);
  const [payAmount, setPayAmount] = useState("");
  const [newName, setNewName] = useState("");
  const [newPhone, setNewPhone] = useState("");
  const [loading, setLoading] = useState(false);
  const [banner, setBanner] = useState(null);

  useEffect(() => {
    if (focusedCustomerId) {
      setSelectedId(focusedCustomerId);
    }
  }, [focusedCustomerId]);

  useEffect(() => {
    if (!selectedId && customers.length > 0) {
      setSelectedId(customers[0].id);
    }
  }, [customers, selectedId]);

  const loadTransactions = async (custId) => {
    if (!custId) return;
    try {
      const data = await apiRequest(`/api/khata/customers/${custId}/transactions`);
      setActiveCustomer(data.customer);
      setTransactions(data.transactions || []);
    } catch (err) {
      setBanner({ type: "error", text: err.message });
    }
  };

  useEffect(() => {
    loadTransactions(selectedId);
  }, [selectedId, customers]);

  const handleRecordPayment = async (e) => {
    e.preventDefault();
    const amt = parseFloat(payAmount);
    if (!selectedId || isNaN(amt) || amt <= 0) return;
    setLoading(true);
    try {
      await apiRequest(`/api/khata/customers/${selectedId}/pay`, {
        method: "POST",
        body: JSON.stringify({ amount: amt, note: "Payment Received" }),
      });
      setPayAmount("");
      await onRefreshCustomers();
      await loadTransactions(selectedId);
      setBanner({ type: "success", text: `Recorded ₹${amt.toFixed(2)} payment.` });
    } catch (err) {
      setBanner({ type: "error", text: err.message });
    } finally {
      setLoading(false);
    }
  };

  const handleAddCustomer = async (e) => {
    e.preventDefault();
    if (!newName.trim()) return;
    setLoading(true);
    try {
      const created = await apiRequest("/api/khata/customers", {
        method: "POST",
        body: JSON.stringify({ name: newName.trim(), phone: newPhone.trim() }),
      });
      setNewName("");
      setNewPhone("");
      await onRefreshCustomers();
      setSelectedId(created.id);
      if (onSelectCustomer) onSelectCustomer(created.id);
      setBanner({ type: "success", text: `Added customer ${created.name}.` });
    } catch (err) {
      setBanner({ type: "error", text: err.message });
    } finally {
      setLoading(false);
    }
  };

  const totalDues = customers.reduce((sum, c) => sum + Number(c.total_balance || 0), 0);

  return (
    <div className="space-y-4">
      {banner && (
        <div
          className={`px-4 py-3 rounded-xl font-medium text-sm flex items-center justify-between ${
            banner.type === "success"
              ? "bg-emerald-100 text-emerald-900 border border-emerald-300"
              : "bg-red-100 text-red-900 border border-red-300"
          }`}
        >
          <span>{banner.text}</span>
          <button onClick={() => setBanner(null)} className="text-xs font-bold underline ml-3">
            Dismiss
          </button>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* Left: Customers List */}
        <div className="lg:col-span-5 bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden flex flex-col">
          <div className="px-4 py-3.5 bg-slate-900 text-white flex items-center justify-between">
            <div className="flex items-center gap-2">
              <BookOpen className="w-5 h-5 text-amber-400" />
              <h2 className="font-bold text-lg">Khata Customers</h2>
            </div>
            <span className="text-xs font-bold px-2.5 py-1 rounded-full bg-amber-500/20 text-amber-300">
              Total Due: ₹{totalDues.toFixed(0)}
            </span>
          </div>

          <div className="divide-y divide-slate-100 max-h-[380px] overflow-y-auto">
            {customers.map((c) => {
              const isSelected = Number(c.id) === Number(selectedId);
              return (
                <button
                  key={c.id}
                  type="button"
                  onClick={() => {
                    setSelectedId(c.id);
                    if (onSelectCustomer) onSelectCustomer(c.id);
                  }}
                  className={`w-full text-left px-4 py-3.5 flex items-center justify-between transition-colors ${
                    isSelected ? "bg-amber-50 border-l-4 border-amber-500" : "hover:bg-slate-50"
                  }`}
                >
                  <div>
                    <div className="font-bold text-slate-900">{c.name}</div>
                    {c.phone && (
                      <div className="text-xs text-slate-500 flex items-center gap-1 mt-0.5">
                        <Phone className="w-3 h-3" /> {c.phone}
                      </div>
                    )}
                  </div>
                  <div className="text-right">
                    <div
                      className={`font-extrabold text-base ${
                        c.total_balance > 0 ? "text-red-600" : "text-emerald-600"
                      }`}
                    >
                      ₹{Number(c.total_balance).toFixed(2)}
                    </div>
                    <div className="text-[11px] text-slate-400">
                      {c.total_balance > 0 ? "Due" : "Settled"}
                    </div>
                  </div>
                </button>
              );
            })}
          </div>

          <form onSubmit={handleAddCustomer} className="p-3 bg-slate-50 border-t border-slate-200 flex gap-2">
            <input
              type="text"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              placeholder="New customer name"
              required
              className="flex-1 px-3 py-2 rounded-xl border border-slate-300 text-sm bg-white"
            />
            <input
              type="text"
              value={newPhone}
              onChange={(e) => setNewPhone(e.target.value)}
              placeholder="Phone"
              className="w-28 px-3 py-2 rounded-xl border border-slate-300 text-sm bg-white"
            />
            <button
              type="submit"
              disabled={loading}
              className="px-3 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 text-white font-bold text-sm flex items-center gap-1"
            >
              <UserPlus className="w-4 h-4" />
            </button>
          </form>
        </div>

        {/* Right: Customer Ledger & Record Payment */}
        <div className="lg:col-span-7 bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden flex flex-col">
          {activeCustomer ? (
            <>
              <div className="p-4 border-b border-slate-200 flex flex-wrap items-center justify-between gap-3 bg-slate-50">
                <div>
                  <h3 className="text-xl font-extrabold text-slate-900">{activeCustomer.name}</h3>
                  <p className="text-xs text-slate-500">
                    {activeCustomer.phone || "No phone"} • {transactions.length} transactions
                  </p>
                </div>
                <div className="text-right">
                  <div className="text-xs font-bold uppercase text-slate-500">Current Balance</div>
                  <div
                    className={`text-2xl font-black ${
                      activeCustomer.total_balance > 0 ? "text-red-600" : "text-emerald-600"
                    }`}
                  >
                    ₹{Number(activeCustomer.total_balance).toFixed(2)}
                  </div>
                </div>
              </div>

              <form
                onSubmit={handleRecordPayment}
                className="p-4 border-b border-slate-200 flex flex-wrap sm:flex-nowrap gap-2 items-center bg-emerald-50/50"
              >
                <div className="relative flex-1">
                  <IndianRupee className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type="number"
                    step="1"
                    min="1"
                    value={payAmount}
                    onChange={(e) => setPayAmount(e.target.value)}
                    placeholder="Enter payment received (₹)"
                    className="w-full pl-9 pr-3 py-2.5 rounded-xl border border-slate-300 text-sm font-semibold bg-white focus:outline-none focus:ring-2 focus:ring-emerald-600"
                  />
                </div>
                <button
                  type="submit"
                  disabled={loading || !payAmount}
                  className="px-5 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 disabled:opacity-40 text-white font-bold text-sm"
                >
                  Record Payment
                </button>
              </form>

              <div className="divide-y divide-slate-100 max-h-[380px] overflow-y-auto">
                {transactions.length === 0 ? (
                  <div className="p-8 text-center text-slate-400 text-sm">
                    No transactions recorded yet.
                  </div>
                ) : (
                  transactions.map((tx) => {
                    const isCredit = tx.type === "credit";
                    return (
                      <div key={tx.id} className="px-4 py-3 flex items-center justify-between gap-3">
                        <div className="flex items-start gap-3">
                          <div
                            className={`mt-0.5 p-2 rounded-xl ${
                              isCredit ? "bg-red-100 text-red-700" : "bg-emerald-100 text-emerald-700"
                            }`}
                          >
                            {isCredit ? (
                              <ArrowUpRight className="w-4 h-4" />
                            ) : (
                              <ArrowDownLeft className="w-4 h-4" />
                            )}
                          </div>
                          <div>
                            <div className="font-semibold text-slate-900 text-sm">
                              {tx.items_summary || (isCredit ? "Credit Bill" : "Payment Received")}
                            </div>
                            <div className="text-xs text-slate-400">
                              {new Date(tx.created_at).toLocaleString()}
                            </div>
                          </div>
                        </div>
                        <div className="text-right">
                          <div
                            className={`font-extrabold text-base ${
                              isCredit ? "text-red-600" : "text-emerald-600"
                            }`}
                          >
                            {isCredit ? "+" : "-"}₹{Number(tx.amount).toFixed(2)}
                          </div>
                          <span
                            className={`text-[10px] font-bold uppercase px-1.5 py-0.5 rounded ${
                              isCredit ? "bg-red-50 text-red-700" : "bg-emerald-50 text-emerald-700"
                            }`}
                          >
                            {tx.type}
                          </span>
                        </div>
                      </div>
                    );
                  })
                )}
              </div>
            </>
          ) : (
            <div className="p-10 text-center text-slate-400">Select a customer to view ledger.</div>
          )}
        </div>
      </div>
    </div>
  );
}
