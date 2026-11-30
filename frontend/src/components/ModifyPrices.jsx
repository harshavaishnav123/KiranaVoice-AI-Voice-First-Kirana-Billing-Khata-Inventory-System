import React, { useMemo, useState } from "react";
import { Check, Edit3, Plus, Search, Trash2 } from "lucide-react";
import VoiceBar from "./VoiceBar";
import { apiRequest } from "../api";
import { speakText } from "../utils/speech";

export default function ModifyPrices({
  inventory,
  onRefreshInventory,
  ttsEnabled,
  onToggleTts,
}) {
  const [search, setSearch] = useState("");
  const [editingId, setEditingId] = useState(null);
  const [editPrice, setEditPrice] = useState("");
  const [editUnit, setEditUnit] = useState("kg");
  const [editAliases, setEditAliases] = useState("");
  const [addingAliasId, setAddingAliasId] = useState(null);
  const [quickAlias, setQuickAlias] = useState("");

  const [newName, setNewName] = useState("");
  const [newPrice, setNewPrice] = useState("");
  const [newUnit, setNewUnit] = useState("kg");
  const [newAliases, setNewAliases] = useState("");

  const [loading, setLoading] = useState(false);
  const [lastTrace, setLastTrace] = useState(null);
  const [banner, setBanner] = useState(null);

  const filtered = useMemo(() => {
    const q = search.toLowerCase().trim();
    if (!q) return inventory;
    return inventory.filter(
      (it) =>
        it.name.toLowerCase().includes(q) ||
        (it.aliases || []).some((a) => a.toLowerCase().includes(q))
    );
  }, [inventory, search]);

  const handleVoiceCommand = async (rawText, sourceLang = "auto") => {
    setLoading(true);
    setBanner(null);
    try {
      const res = await apiRequest("/api/voice/parse", {
        method: "POST",
        body: JSON.stringify({
          text: rawText,
          mode: "inventory",
          source_lang: sourceLang,
          auto_apply_inventory: true,
        }),
      });

      setLastTrace({
        original_text: res.original_text,
        translated_text: res.translated_text,
        intent: res.intent,
        parser_used: res.parser_used,
      });

      if (res.inventory_action_result) {
        await onRefreshInventory();
        setBanner({ type: "success", text: res.inventory_action_result });
        speakText(res.inventory_action_result, ttsEnabled, "en-IN");
      } else {
        setBanner({
          type: "error",
          text: `Could not apply inventory update from "${rawText}". Try "Aalu ka rate 35 rupaye kar do".`,
        });
      }
    } catch (err) {
      setBanner({ type: "error", text: err.message });
    } finally {
      setLoading(false);
    }
  };

  const startEdit = (item) => {
    setEditingId(item.id);
    setEditPrice(String(item.price_per_unit));
    setEditUnit(item.unit);
    setEditAliases((item.aliases || []).join(", "));
  };

  const saveEdit = async (itemId) => {
    const parsedPrice = parseFloat(editPrice);
    if (isNaN(parsedPrice) || parsedPrice < 0) return;
    const aliasesList = editAliases
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    setLoading(true);
    try {
      await apiRequest(`/api/inventory/${itemId}`, {
        method: "PUT",
        body: JSON.stringify({
          price_per_unit: parsedPrice,
          unit: editUnit,
          aliases: aliasesList,
        }),
      });
      setEditingId(null);
      await onRefreshInventory();
      setBanner({ type: "success", text: "Item price & aliases updated." });
    } catch (err) {
      setBanner({ type: "error", text: err.message });
    } finally {
      setLoading(false);
    }
  };

  const handleQuickAddAlias = async (itemId) => {
    const val = quickAlias.trim();
    if (!val) return;
    setLoading(true);
    try {
      await apiRequest(`/api/inventory/${itemId}/aliases`, {
        method: "POST",
        body: JSON.stringify({ alias: val }),
      });
      setAddingAliasId(null);
      setQuickAlias("");
      await onRefreshInventory();
      setBanner({ type: "success", text: `Added alias "${val}".` });
    } catch (err) {
      setBanner({ type: "error", text: err.message });
    } finally {
      setLoading(false);
    }
  };

  const handleRemoveAlias = async (itemId, aliasToRemove) => {
    setLoading(true);
    try {
      await apiRequest(`/api/inventory/${itemId}/aliases/remove`, {
        method: "POST",
        body: JSON.stringify({ alias: aliasToRemove }),
      });
      await onRefreshInventory();
      setBanner({ type: "success", text: `Removed alias "${aliasToRemove}".` });
    } catch (err) {
      setBanner({ type: "error", text: err.message });
    } finally {
      setLoading(false);
    }
  };

  const handleAddItem = async (e) => {
    e.preventDefault();
    const p = parseFloat(newPrice);
    if (!newName.trim() || isNaN(p)) return;
    setLoading(true);
    try {
      const aliases = newAliases
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      await apiRequest("/api/inventory", {
        method: "POST",
        body: JSON.stringify({
          name: newName.trim(),
          price_per_unit: p,
          unit: newUnit,
          aliases: aliases.length ? aliases : [newName.trim().toLowerCase()],
        }),
      });
      setNewName("");
      setNewPrice("");
      setNewAliases("");
      await onRefreshInventory();
      setBanner({ type: "success", text: `Added "${newName.trim()}" to inventory.` });
    } catch (err) {
      setBanner({ type: "error", text: err.message });
    } finally {
      setLoading(false);
    }
  };

  const handleDelete = async (id, name) => {
    setLoading(true);
    try {
      await apiRequest(`/api/inventory/${id}`, { method: "DELETE" });
      await onRefreshInventory();
      setBanner({ type: "success", text: `Deleted ${name}.` });
    } catch (err) {
      setBanner({ type: "error", text: err.message });
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-4">
      <VoiceBar
        onSubmitCommand={handleVoiceCommand}
        loading={loading}
        ttsEnabled={ttsEnabled}
        onToggleTts={onToggleTts}
        lastTrace={lastTrace}
        placeholder="Update price or add item by voice (e.g. 'Aalu ka rate 35 rupaye kar do')..."
        quickCommands={[
          "Aalu ka rate 35 rupaye kar do",
          "Add new item besan 90 rupees kg",
          "Add alias bangaladumpa to potato",
          "Remove alias bangaladumpa from potato",
          "Remove Basmati rice from the list",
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

      {/* Add New Item Form */}
      <form
        onSubmit={handleAddItem}
        className="bg-white rounded-2xl border border-slate-200 shadow-sm p-4 grid grid-cols-1 sm:grid-cols-12 gap-2.5 items-end"
      >
        <div className="sm:col-span-4">
          <label className="block text-xs font-bold text-slate-600 mb-1">New Item Name</label>
          <input
            type="text"
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            placeholder="e.g. Besan"
            required
            className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-600"
          />
        </div>
        <div className="sm:col-span-2">
          <label className="block text-xs font-bold text-slate-600 mb-1">Price (₹)</label>
          <input
            type="number"
            step="0.5"
            value={newPrice}
            onChange={(e) => setNewPrice(e.target.value)}
            placeholder="80"
            required
            className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-600"
          />
        </div>
        <div className="sm:col-span-2">
          <label className="block text-xs font-bold text-slate-600 mb-1">Unit</label>
          <select
            value={newUnit}
            onChange={(e) => setNewUnit(e.target.value)}
            className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-emerald-600"
          >
            <option value="kg">kg</option>
            <option value="litre">litre</option>
            <option value="packet">packet</option>
            <option value="piece">piece</option>
          </select>
        </div>
        <div className="sm:col-span-2">
          <label className="block text-xs font-bold text-slate-600 mb-1">Aliases (optional)</label>
          <input
            type="text"
            value={newAliases}
            onChange={(e) => setNewAliases(e.target.value)}
            placeholder="besan, gram flour"
            className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-600"
          />
        </div>
        <div className="sm:col-span-2">
          <button
            type="submit"
            disabled={loading}
            className="w-full flex items-center justify-center gap-1.5 py-2 px-3 rounded-xl bg-slate-900 hover:bg-slate-800 text-white font-bold text-sm"
          >
            <Plus className="w-4 h-4" /> Add Item
          </button>
        </div>
      </form>

      {/* Search + Inventory List */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="p-3.5 border-b border-slate-200 flex items-center justify-between gap-3">
          <div className="relative flex-1 max-w-md">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search items or Hindi aliases (e.g. aalu, chawal)..."
              className="w-full pl-9 pr-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-600"
            />
          </div>
          <span className="text-xs font-bold text-slate-500">{filtered.length} items</span>
        </div>

        <div className="divide-y divide-slate-100 max-h-[520px] overflow-y-auto">
          {filtered.map((item) => {
            const isEditing = editingId === item.id;
            return (
              <div
                key={item.id}
                className="px-4 py-3 flex flex-wrap sm:flex-nowrap items-center justify-between gap-3 hover:bg-slate-50"
              >
                <div className="min-w-0 flex-1">
                  <div className="font-bold text-slate-900">{item.name}</div>
                  <div className="flex flex-wrap items-center gap-1.5 mt-1">
                    {(item.aliases || []).map((al) => (
                      <span
                        key={al}
                        className="inline-flex items-center gap-1 text-[11px] px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 border border-slate-200"
                      >
                        <span>{al}</span>
                        <button
                          type="button"
                          onClick={() => handleRemoveAlias(item.id, al)}
                          className="text-slate-400 hover:text-red-600 font-bold leading-none"
                          title={`Remove alias "${al}"`}
                        >
                          ×
                        </button>
                      </span>
                    ))}
                    {addingAliasId === item.id ? (
                      <span className="inline-flex items-center gap-1">
                        <input
                          type="text"
                          autoFocus
                          value={quickAlias}
                          onChange={(e) => setQuickAlias(e.target.value)}
                          onKeyDown={(e) => {
                            if (e.key === "Enter") {
                              e.preventDefault();
                              handleQuickAddAlias(item.id);
                            } else if (e.key === "Escape") {
                              setAddingAliasId(null);
                              setQuickAlias("");
                            }
                          }}
                          placeholder="new alias..."
                          className="w-28 px-2 py-0.5 text-xs rounded-md border border-emerald-500 focus:outline-none"
                        />
                        <button
                          type="button"
                          onClick={() => handleQuickAddAlias(item.id)}
                          className="text-[11px] px-2 py-0.5 rounded bg-emerald-600 text-white font-bold"
                        >
                          Add
                        </button>
                      </span>
                    ) : (
                      <button
                        type="button"
                        onClick={() => {
                          setAddingAliasId(item.id);
                          setQuickAlias("");
                        }}
                        className="text-[11px] px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 hover:bg-emerald-100 font-semibold border border-emerald-200"
                      >
                        + Alias
                      </button>
                    )}
                  </div>
                </div>

                {isEditing ? (
                  <div className="flex flex-wrap items-center gap-2">
                    <input
                      type="text"
                      value={editAliases}
                      onChange={(e) => setEditAliases(e.target.value)}
                      placeholder="Aliases (comma-separated)"
                      className="w-48 px-2.5 py-1.5 rounded-lg border border-slate-300 text-xs"
                    />
                    <input
                      type="number"
                      step="0.5"
                      value={editPrice}
                      onChange={(e) => setEditPrice(e.target.value)}
                      className="w-24 px-2.5 py-1.5 rounded-lg border border-emerald-500 text-sm font-bold"
                    />
                    <select
                      value={editUnit}
                      onChange={(e) => setEditUnit(e.target.value)}
                      className="px-2 py-1.5 rounded-lg border border-slate-300 text-sm bg-white"
                    >
                      <option value="kg">kg</option>
                      <option value="litre">litre</option>
                      <option value="packet">packet</option>
                      <option value="piece">piece</option>
                    </select>
                    <button
                      type="button"
                      onClick={() => saveEdit(item.id)}
                      className="p-2 rounded-lg bg-emerald-600 text-white hover:bg-emerald-700"
                    >
                      <Check className="w-4 h-4" />
                    </button>
                  </div>
                ) : (
                  <div className="flex items-center gap-3">
                    <span className="font-extrabold text-slate-900 text-base">
                      ₹{Number(item.price_per_unit).toFixed(2)}{" "}
                      <span className="text-xs font-medium text-slate-500">/ {item.unit}</span>
                    </span>
                    <button
                      type="button"
                      onClick={() => startEdit(item)}
                      className="p-1.5 rounded-lg text-slate-500 hover:text-emerald-700 hover:bg-emerald-50"
                      title="Edit price"
                    >
                      <Edit3 className="w-4 h-4" />
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDelete(item.id, item.name)}
                      className="p-1.5 rounded-lg text-slate-400 hover:text-red-600 hover:bg-red-50"
                      title="Delete item"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
