import { useState, useEffect, useRef } from "react";
import { clsx } from "clsx";
import { Search, ChevronDown, X } from "lucide-react";
import { useDebounce } from "@/hooks/useDebounce";

export interface SymbolPickerProps {
  value: string;
  onChange: (symbol: string) => void;
  symbols?: string[];
  placeholder?: string;
}

const DEFAULT_SYMBOLS = [
  "RELIANCE",
  "TCS",
  "INFY",
  "HDFCBANK",
  "ICICIBANK",
  "SBIN",
  "BHARTIARTL",
  "ITC",
  "HINDUNILVR",
  "LT",
];

const SymbolPicker = ({
  value,
  onChange,
  symbols = DEFAULT_SYMBOLS,
  placeholder = "Search symbol...",
}: SymbolPickerProps) => {
  const [isOpen, setIsOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const debouncedQuery = useDebounce(searchQuery, 300);
  const containerRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const filteredSymbols = debouncedQuery
    ? symbols.filter((symbol) =>
        symbol.toLowerCase().includes(debouncedQuery.toLowerCase())
      )
    : symbols;

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (
        containerRef.current &&
        !containerRef.current.contains(e.target as Node)
      ) {
        setIsOpen(false);
      }
    };

    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  const handleSelect = (symbol: string) => {
    onChange(symbol);
    setIsOpen(false);
    setSearchQuery("");
  };

  const handleClear = () => {
    onChange("");
    setSearchQuery("");
    inputRef.current?.focus();
  };

  return (
    <div ref={containerRef} className="relative w-full">
      <div className="relative">
        <input
          ref={inputRef}
          type="text"
          value={isOpen ? searchQuery : value}
          onChange={(e) => {
            setSearchQuery(e.target.value);
            if (!isOpen) setIsOpen(true);
          }}
          onFocus={() => setIsOpen(true)}
          placeholder={placeholder}
          className="w-full rounded-lg border border-slate-600 bg-surface-700 py-2 pl-10 pr-20 text-sm text-slate-200 transition-colors placeholder:text-slate-500 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:ring-offset-2 focus:ring-offset-surface-800"
        />
        <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
        <div className="absolute right-2 top-1/2 flex -translate-y-1/2 gap-1">
          {value && (
            <button
              type="button"
              onClick={handleClear}
              className="rounded p-1 text-slate-400 transition-colors hover:bg-surface-600 hover:text-slate-200"
              aria-label="Clear selection"
            >
              <X className="h-4 w-4" />
            </button>
          )}
          <button
            type="button"
            onClick={() => setIsOpen(!isOpen)}
            className="rounded p-1 text-slate-400 transition-colors hover:bg-surface-600 hover:text-slate-200"
            aria-label="Toggle dropdown"
          >
            <ChevronDown
              className={clsx(
                "h-4 w-4 transition-transform",
                isOpen && "rotate-180"
              )}
            />
          </button>
        </div>
      </div>

      {isOpen && (
        <div className="absolute z-10 mt-1 max-h-60 w-full overflow-auto rounded-lg border border-slate-700 bg-surface-800 py-1 shadow-xl">
          {filteredSymbols.length === 0 ? (
            <div className="px-4 py-3 text-center text-sm text-slate-400">
              No symbols found
            </div>
          ) : (
            filteredSymbols.map((symbol) => (
              <button
                key={symbol}
                type="button"
                onClick={() => handleSelect(symbol)}
                className={clsx(
                  "w-full px-4 py-2 text-left text-sm transition-colors hover:bg-surface-700",
                  value === symbol
                    ? "bg-indigo-500/20 text-indigo-400"
                    : "text-slate-200"
                )}
              >
                <div className="font-medium">{symbol}</div>
              </button>
            ))
          )}
        </div>
      )}
    </div>
  );
};

export default SymbolPicker;
