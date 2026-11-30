import React, { useMemo, useState } from "react";
import { QRCodeSVG } from "qrcode.react";
import {
  CheckCircle2,
  CreditCard,
  Minus,
  Plus,
  Receipt,
  ShoppingBag,
  Trash2,
  UserPlus,
  Wallet,
} from "lucide-react";
import VoiceBar from "./VoiceBar";
import { apiRequest } from "../api";
import { playSuccessChime, speakText } from "../utils/speech";

export default function CustomerMode({
  customers,
  ttsEnabled,
  onToggleTts,
  onNavigateToKhata,
  onSaleCompleted,
}) {
  const [billingActive, setBillingActive] = useState(true);
  const [cart, setCart] = useState([]);
  const [flashedIds, setFlashedIds] = useState({});
  const [checkoutOpen, setCheckoutOpen] = useState(false);
  const [selectedCustomerId, setSelectedCustomerId] = useState(
    customers[0]?.id ? String(customers[0].id) : ""
  );
  const [loading, setLoading] = useState(false);
  const [lastTrace, setLastTrace] = useState(null);
  const [banner, setBanner] = useState(null);

  const grandTotal = useMemo(
    () => Math.round(cart.reduce((sum, it) => sum + it.price * it.qty, 0) * 100) / 100,
    [cart]
  );

  const triggerFlash = (keys) => {
    const now = Date.now();
    const map = {};
    keys.forEach((k) => {
      map[k] = now;
    });
    setFlashedIds((prev) => ({ ...prev, ...map }));
    setTimeout(() => {
      setFlashedIds((prev) => {
        const next = { ...prev };
        keys.forEach((k) => {
          if (next[k] === now) delete next[k];
        });
        return next;
      });
    }, 1050);
  };

  const resetBill = () => {
    setCart([]);
    setCheckoutOpen(false);
    setBillingActive(true);
  };

  const prepareVerifiedCartForBilling = () => {
    const verified = cart.filter((it) => it.matched);
    const unverified = cart.filter((it) => !it.matched);
    if (unverified.length > 0) {
      setCart(verified);
      const removedNames = unverified.map((u) => u.name).join(", ");
      setBanner({
        type: "error",
        text: `Removed unverified item(s) not in inventory: ${removedNames}.`,
      });
    }
    return verified;
  };

  const handleCheckout = async (method, customerOverride = null) => {
    const verifiedCart = prepareVerifiedCartForBilling();
    if (verifiedCart.length === 0) {
      setCheckoutOpen(false);
      setBanner({ type: "error", text: "No verified items in cart to bill." });
      return;
    }
    const verifiedTotal =
      Math.round(verifiedCart.reduce((sum, it) => sum + it.price * it.qty, 0) * 100) / 100;

    let custId = null;
    let custName = null;
    if (method === "khata") {
      if (customerOverride) {
        custId = customerOverride.id || null;
        custName = customerOverride.name || null;
      } else {
        const chosen = customers.find((c) => String(c.id) === String(selectedCustomerId));
        if (!chosen) {
          setBanner({ type: "error", text: "Please select a Khata customer." });
          return;
        }
        custId = chosen.id;
        custName = chosen.name;
      }
    }

    setLoading(true);
    try {
      const res = await apiRequest("/api/sales/checkout", {
        method: "POST",
        body: JSON.stringify({
          items: verifiedCart.map((c) => ({
            inventory_id: c.inventory_id,
            name: c.name,
            qty: c.qty,
            unit: c.unit,
            price: c.price,
            total: Math.round(c.price * c.qty * 100) / 100,
          })),
          total_amount: verifiedTotal,
          payment_method: method,
          customer_id: custId,
          customer_name: custName,
        }),
      });

      playSuccessChime();
      await onSaleCompleted();

      if (method === "khata") {
        speakText(
          `${res.customer_name} ke khata mein ${verifiedTotal} rupaye add ho gaye.`,
          ttsEnabled,
          "hi-IN"
        );
        resetBill();
        onNavigateToKhata(res.customer_id);
      } else {
        speakText(
          `Payment received. ${verifiedTotal} rupees ${method.toUpperCase()} confirmed. Dhanyavaad!`,
          ttsEnabled,
          "hi-IN"
        );
        setBanner({
          type: "success",
          text: `Bill #${res.bill_id} paid via ${method.toUpperCase()} (₹${verifiedTotal}). Ready for next customer!`,
        });
        resetBill();
      }
    } catch (err) {
      setBanner({ type: "error", text: err.message });
    } finally {
      setLoading(false);
    }
  };

  const handleVoiceCommand = async (rawText, sourceLang = "auto") => {
    setLoading(true);
    setBanner(null);
    try {
      const res = await apiRequest("/api/voice/parse", {
        method: "POST",
        body: JSON.stringify({ text: rawText, mode: "billing", source_lang: sourceLang }),
      });

      setLastTrace({
        original_text: res.original_text,
        translated_text: res.translated_text,
        intent: res.intent,
        parser_used: res.parser_used,
      });

      const intent = res.intent;

      if (intent === "start_billing") {
        resetBill();
        setBanner({ type: "success", text: "New bill started! Speak items to add." });
        speakText("Naya bill shuru ho gaya hai. Boliye kya dena hai?", ttsEnabled, "hi-IN");
        return;
      }

      if (intent === "add_item") {
        if (!billingActive) setBillingActive(true);
        if (!res.items || res.items.length === 0) {
          setBanner({ type: "error", text: `Could not recognize items in "${rawText}".` });
          return;
        }
        const flashed = [];
        setCart((prev) => {
          const next = [...prev];
          for (const incoming of res.items) {
            const key = incoming.inventory_id ? `id-${incoming.inventory_id}` : `name-${incoming.name.toLowerCase()}`;
            flashed.push(key);
            const idx = next.findIndex((c) => c.key === key);
            if (idx >= 0) {
              next[idx] = {
                ...next[idx],
                qty: Math.round((next[idx].qty + incoming.qty) * 100) / 100,
              };
            } else {
              next.push({
                key,
                inventory_id: incoming.inventory_id,
                name: incoming.name,
                qty: incoming.qty,
                unit: incoming.unit,
                price: incoming.price,
                matched: incoming.matched,
              });
            }
          }
          return next;
        });
        triggerFlash(flashed);
        const summary = res.items.map((i) => `${i.qty} ${i.unit} ${i.name}`).join(", ");
        speakText(`Added ${summary}`, ttsEnabled, "en-IN");
        return;
      }

      if (intent === "update_item") {
        if (!res.items || res.items.length === 0) return;
        const flashed = [];
        setCart((prev) => {
          const next = [...prev];
          for (const incoming of res.items) {
            const key = incoming.inventory_id ? `id-${incoming.inventory_id}` : `name-${incoming.name.toLowerCase()}`;
            const idx = next.findIndex(
              (c) => c.key === key || c.name.toLowerCase().includes(incoming.name.toLowerCase())
            );
            if (idx >= 0) {
              flashed.push(next[idx].key);
              next[idx] = { ...next[idx], qty: incoming.qty, unit: incoming.unit || next[idx].unit };
            }
          }
          return next;
        });
        triggerFlash(flashed);
        const it = res.items[0];
        speakText(`Updated ${it.name} to ${it.qty} ${it.unit}`, ttsEnabled, "en-IN");
        return;
      }

      if (intent === "remove_item") {
        if (!res.items || res.items.length === 0) return;
        const namesToRemove = res.items.map((i) => i.name.toLowerCase());
        setCart((prev) =>
          prev.filter(
            (c) =>
              !namesToRemove.some(
                (n) => c.name.toLowerCase().includes(n) || n.includes(c.name.toLowerCase())
              )
          )
        );
        speakText(`Removed ${res.items.map((i) => i.name).join(", ")}`, ttsEnabled, "en-IN");
        return;
      }

      if (intent === "complete_bill") {
        const verified = prepareVerifiedCartForBilling();
        if (verified.length === 0) {
          setCheckoutOpen(false);
          setBanner({ type: "error", text: "No verified items in cart. Unverified items were removed." });
          return;
        }
        const verifiedTotal =
          Math.round(verified.reduce((sum, it) => sum + it.price * it.qty, 0) * 100) / 100;
        setCheckoutOpen(true);
        speakText(`Kul bill ${verifiedTotal} rupaye hua hai. UPI ya cash se payment karein.`, ttsEnabled, "hi-IN");
        return;
      }

      if (intent === "confirm_payment") {
        const pm = res.payment_method === "upi" ? "upi" : "cash";
        await handleCheckout(pm);
        return;
      }

      if (intent === "add_to_khata") {
        const custObj = res.customer || (res.customer_name ? { name: res.customer_name } : null);
        if (!custObj) {
          setCheckoutOpen(true);
          setBanner({ type: "error", text: "Customer name not recognized. Select customer below." });
          return;
        }
        await handleCheckout("khata", custObj);
      }
    } catch (err) {
      setBanner({ type: "error", text: err.message });
    } finally {
      setLoading(false);
    }
  };

  const adjustQty = (key, delta) => {
    setCart((prev) =>
      prev
        .map((it) => {
          if (it.key !== key) return it;
          const step = it.unit === "kg" || it.unit === "litre" ? 0.5 : 1;
          const nextQty = Math.round((it.qty + delta * step) * 100) / 100;
          return nextQty > 0 ? { ...it, qty: nextQty } : null;
        })
        .filter(Boolean)
    );
    triggerFlash([key]);
  };

  const removeLine = (key) => {
    setCart((prev) => prev.filter((it) => it.key !== key));
  };

  const upiUri = `upi://pay?pa=kirana@upi&pn=KiranaShop&am=${grandTotal.toFixed(2)}&cu=INR`;

  return (
    <div className="space-y-4">
      <VoiceBar
        onSubmitCommand={handleVoiceCommand}
        loading={loading}
        ttsEnabled={ttsEnabled}
        onToggleTts={onToggleTts}
        lastTrace={lastTrace}
        quickCommands={[
          "1 kilo aalu, aadha kilo aata, 2 packet doodh",
          "Aalu 2 kilo kar do",
          "Doodh hata do",
          "Bill banao",
          "Payment hua",
          "Sharma ji ke khata mein add karo",
        ]}
      />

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
        {/* Left: Live Voice Cart */}
        <div className="lg:col-span-7 bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden flex flex-col">
          <div className="px-4 py-3.5 bg-slate-900 text-white flex items-center justify-between">
            <div className="flex items-center gap-2">
              <ShoppingBag className="w-5 h-5 text-emerald-400" />
              <h2 className="font-bold text-lg">Live Customer Bill</h2>
              <span className="text-xs px-2 py-0.5 rounded-full bg-emerald-500/20 text-emerald-300 font-semibold">
                {cart.length} {cart.length === 1 ? "item" : "items"}
              </span>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={resetBill}
                className="text-xs px-3 py-1.5 rounded-lg bg-slate-700 hover:bg-slate-600 font-semibold"
              >
                Start New Bill
              </button>
            </div>
          </div>

          {cart.length === 0 ? (
            <div className="p-10 text-center text-slate-500 space-y-2 flex-1 flex flex-col items-center justify-center">
              <ShoppingBag className="w-12 h-12 text-slate-300" />
              <p className="font-semibold text-slate-700">Cart is empty</p>
              <p className="text-sm max-w-sm">
                Click <strong>Speak</strong> or dictate via Wispr Flow: e.g.{" "}
                <em>“1 kilo aalu, aadha kilo aata, 2 packet doodh”</em>
              </p>
            </div>
          ) : (
            <div className="divide-y divide-slate-100 flex-1">
              {cart.map((item) => {
                const lineTotal = Math.round(item.price * item.qty * 100) / 100;
                const isFlashing = Boolean(flashedIds[item.key]);
                return (
                  <div
                    key={item.key}
                    className={`px-4 py-3 flex items-center justify-between gap-3 transition-colors ${
                      isFlashing ? "animate-flash-green" : "bg-white"
                    }`}
                  >
                    <div className="min-w-0 flex-1">
                      <div className="font-bold text-slate-900 truncate flex items-center gap-2">
                        <span>{item.name}</span>
                        {!item.matched && (
                          <span className="text-[10px] px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 font-semibold">
                            Unlisted
                          </span>
                        )}
                      </div>
                      <div className="text-xs text-slate-500">
                        ₹{item.price} / {item.unit}
                      </div>
                    </div>

                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => adjustQty(item.key, -1)}
                        className="w-8 h-8 rounded-lg bg-slate-100 hover:bg-slate-200 flex items-center justify-center text-slate-700"
                        aria-label="Decrease quantity"
                      >
                        <Minus className="w-4 h-4" />
                      </button>
                      <span className="w-20 text-center font-bold text-sm text-slate-900">
                        {item.qty} {item.unit}
                      </span>
                      <button
                        type="button"
                        onClick={() => adjustQty(item.key, 1)}
                        className="w-8 h-8 rounded-lg bg-slate-100 hover:bg-slate-200 flex items-center justify-center text-slate-700"
                        aria-label="Increase quantity"
                      >
                        <Plus className="w-4 h-4" />
                      </button>
                    </div>

                    <div className="w-20 text-right font-extrabold text-slate-900">
                      ₹{lineTotal.toFixed(2)}
                    </div>

                    <button
                      type="button"
                      onClick={() => removeLine(item.key)}
                      className="p-1.5 text-slate-400 hover:text-red-600 rounded-lg hover:bg-red-50"
                      aria-label="Remove item"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                );
              })}
            </div>
          )}

          <div className="p-4 bg-slate-50 border-t border-slate-200 flex items-center justify-between">
            <div>
              <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                Grand Total
              </div>
              <div className="text-3xl font-black text-slate-900">₹{grandTotal.toFixed(2)}</div>
            </div>

            <button
              type="button"
              disabled={cart.length === 0}
              onClick={() => {
                const verified = prepareVerifiedCartForBilling();
                if (verified.length === 0) {
                  setCheckoutOpen(false);
                  return;
                }
                const verifiedTotal =
                  Math.round(verified.reduce((sum, it) => sum + it.price * it.qty, 0) * 100) / 100;
                setCheckoutOpen(true);
                speakText(
                  `Kul bill ${verifiedTotal} rupaye hua hai. UPI ya cash se payment karein.`,
                  ttsEnabled,
                  "hi-IN"
                );
              }}
              className="flex items-center gap-2 px-6 py-3.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 disabled:opacity-40 text-white font-bold text-base shadow-sm transition-colors"
            >
              <Receipt className="w-5 h-5" />
              Complete Bill
            </button>
          </div>
        </div>

        {/* Right: Checkout Panel & Dynamic UPI QR */}
        <div className="lg:col-span-5 bg-white rounded-2xl border border-slate-200 shadow-sm p-4 sm:p-5 flex flex-col justify-between">
          {!checkoutOpen ? (
            <div className="h-full flex flex-col items-center justify-center text-center py-10 text-slate-500 space-y-3">
              <div className="w-16 h-16 rounded-2xl bg-slate-100 flex items-center justify-center">
                <Receipt className="w-8 h-8 text-slate-400" />
              </div>
              <h3 className="font-bold text-slate-800 text-lg">Checkout & UPI QR</h3>
              <p className="text-sm max-w-xs">
                Say <strong>“Bill banao”</strong> or click <strong>Complete Bill</strong> to
                generate the dynamic UPI QR code, confirm payment, or add to a customer’s Khata.
              </p>
            </div>
          ) : (
            <div className="space-y-5">
              <div className="flex items-center justify-between border-b border-slate-100 pb-3">
                <div>
                  <h3 className="font-extrabold text-xl text-slate-900">Checkout</h3>
                  <p className="text-xs text-slate-500">Scan UPI QR or say “Payment hua” / “Sharma ji ke khata mein add karo”</p>
                </div>
                <span className="text-2xl font-black text-emerald-700">₹{grandTotal.toFixed(2)}</span>
              </div>

              <div className="flex flex-col items-center bg-slate-50 border border-slate-200 rounded-2xl p-4">
                <div className="bg-white p-3 rounded-xl shadow-sm border border-slate-100">
                  <QRCodeSVG value={upiUri} size={172} level="M" />
                </div>
                <p className="mt-2.5 text-xs font-mono text-slate-600 break-all text-center">
                  kirana@upi • ₹{grandTotal.toFixed(2)}
                </p>
              </div>

              {/* Payment Confirmation Buttons */}
              <div className="grid grid-cols-2 gap-2.5">
                <button
                  type="button"
                  disabled={loading}
                  onClick={() => handleCheckout("upi")}
                  className="flex items-center justify-center gap-2 py-3 px-4 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white font-bold shadow-sm"
                >
                  <CheckCircle2 className="w-5 h-5" />
                  UPI Paid
                </button>
                <button
                  type="button"
                  disabled={loading}
                  onClick={() => handleCheckout("cash")}
                  className="flex items-center justify-center gap-2 py-3 px-4 rounded-xl bg-slate-900 hover:bg-slate-800 text-white font-bold shadow-sm"
                >
                  <Wallet className="w-5 h-5" />
                  Cash Paid
                </button>
              </div>

              {/* Add to Khata */}
              <div className="border-t border-slate-200 pt-4 space-y-2.5">
                <label className="block text-xs font-bold uppercase tracking-wider text-slate-600">
                  Or Add to Customer Khata
                </label>
                <div className="flex gap-2">
                  <select
                    value={selectedCustomerId}
                    onChange={(e) => setSelectedCustomerId(e.target.value)}
                    className="flex-1 px-3 py-2.5 rounded-xl border border-slate-300 bg-white font-medium text-slate-900 focus:outline-none focus:ring-2 focus:ring-amber-500"
                  >
                    {customers.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name} (Due: ₹{Number(c.total_balance).toFixed(0)})
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    disabled={loading}
                    onClick={() => handleCheckout("khata")}
                    className="flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-amber-500 hover:bg-amber-600 text-slate-950 font-bold shadow-sm"
                  >
                    <UserPlus className="w-4 h-4" />
                    Add to Khata
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
