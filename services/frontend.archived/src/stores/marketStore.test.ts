/**
 * Tests for marketStore.
 */
import { describe, it, expect, beforeEach } from "vitest";
import { useMarketStore, type CandleData, type TickData } from "./marketStore";

describe("marketStore", () => {
  beforeEach(() => {
    // Reset store state before each test
    useMarketStore.setState({
      candles: new Map(),
      ticks: new Map(),
      watchlist: new Set(),
    });
  });

  describe("initial state", () => {
    it("should have empty candles map", () => {
      const state = useMarketStore.getState();
      expect(state.candles.size).toBe(0);
    });

    it("should have empty ticks map", () => {
      const state = useMarketStore.getState();
      expect(state.ticks.size).toBe(0);
    });

    it("should have empty watchlist", () => {
      const state = useMarketStore.getState();
      expect(state.watchlist.size).toBe(0);
    });
  });

  describe("updateTick", () => {
    it("should add tick for new symbol", () => {
      const { updateTick } = useMarketStore.getState();
      const tick: TickData = {
        symbol: "RELIANCE",
        ltp: 250000,
        volume: 10000,
        timestamp: Date.now(),
      };

      updateTick(tick);

      const state = useMarketStore.getState();
      expect(state.ticks.get("RELIANCE")).toEqual(tick);
    });

    it("should update tick for existing symbol", () => {
      const { updateTick } = useMarketStore.getState();

      updateTick({ symbol: "TCS", ltp: 350000, volume: 5000, timestamp: 1000 });
      updateTick({ symbol: "TCS", ltp: 351000, volume: 5500, timestamp: 2000 });

      const state = useMarketStore.getState();
      expect(state.ticks.get("TCS")?.ltp).toBe(351000);
      expect(state.ticks.get("TCS")?.volume).toBe(5500);
    });

    it("should handle multiple symbols", () => {
      const { updateTick } = useMarketStore.getState();

      updateTick({ symbol: "RELIANCE", ltp: 250000, volume: 1000, timestamp: Date.now() });
      updateTick({ symbol: "TCS", ltp: 350000, volume: 2000, timestamp: Date.now() });
      updateTick({ symbol: "INFY", ltp: 150000, volume: 3000, timestamp: Date.now() });

      const state = useMarketStore.getState();
      expect(state.ticks.size).toBe(3);
    });
  });

  describe("setCandles", () => {
    it("should set candles for a symbol", () => {
      const { setCandles } = useMarketStore.getState();
      const candles: CandleData[] = [
        { time: 1000, open: 100, high: 105, low: 99, close: 102, volume: 1000 },
        { time: 2000, open: 102, high: 108, low: 101, close: 107, volume: 1200 },
      ];

      setCandles("RELIANCE", candles);

      const state = useMarketStore.getState();
      expect(state.candles.get("RELIANCE")).toHaveLength(2);
    });

    it("should replace existing candles", () => {
      const { setCandles } = useMarketStore.getState();

      setCandles("TCS", [
        { time: 1000, open: 100, high: 105, low: 99, close: 102 },
      ]);
      setCandles("TCS", [
        { time: 2000, open: 200, high: 205, low: 199, close: 202 },
        { time: 3000, open: 202, high: 210, low: 200, close: 208 },
      ]);

      const state = useMarketStore.getState();
      expect(state.candles.get("TCS")).toHaveLength(2);
      expect(state.candles.get("TCS")?.[0].open).toBe(200);
    });
  });

  describe("updateCandle", () => {
    it("should add candle to empty symbol", () => {
      const { updateCandle } = useMarketStore.getState();
      const candle: CandleData = {
        time: 1000,
        open: 100,
        high: 105,
        low: 99,
        close: 102,
      };

      updateCandle("RELIANCE", candle);

      const state = useMarketStore.getState();
      expect(state.candles.get("RELIANCE")).toHaveLength(1);
    });

    it("should update existing candle with same timestamp", () => {
      const { setCandles, updateCandle } = useMarketStore.getState();

      setCandles("TCS", [
        { time: 1000, open: 100, high: 105, low: 99, close: 102 },
      ]);

      updateCandle("TCS", {
        time: 1000,
        open: 100,
        high: 110,
        low: 98,
        close: 108,
      });

      const state = useMarketStore.getState();
      expect(state.candles.get("TCS")).toHaveLength(1);
      expect(state.candles.get("TCS")?.[0].high).toBe(110);
      expect(state.candles.get("TCS")?.[0].close).toBe(108);
    });

    it("should add new candle with different timestamp", () => {
      const { setCandles, updateCandle } = useMarketStore.getState();

      setCandles("INFY", [
        { time: 1000, open: 100, high: 105, low: 99, close: 102 },
      ]);

      updateCandle("INFY", {
        time: 2000,
        open: 102,
        high: 108,
        low: 101,
        close: 106,
      });

      const state = useMarketStore.getState();
      expect(state.candles.get("INFY")).toHaveLength(2);
    });
  });

  describe("getCandles", () => {
    it("should return candles for existing symbol", () => {
      const { setCandles, getCandles } = useMarketStore.getState();

      setCandles("RELIANCE", [
        { time: 1000, open: 100, high: 105, low: 99, close: 102 },
      ]);

      expect(getCandles("RELIANCE")).toHaveLength(1);
    });

    it("should return empty array for non-existing symbol", () => {
      const { getCandles } = useMarketStore.getState();
      expect(getCandles("UNKNOWN")).toEqual([]);
    });
  });

  describe("getTick", () => {
    it("should return tick for existing symbol", () => {
      const { updateTick, getTick } = useMarketStore.getState();

      updateTick({ symbol: "TCS", ltp: 350000, volume: 5000, timestamp: Date.now() });

      expect(getTick("TCS")?.ltp).toBe(350000);
    });

    it("should return undefined for non-existing symbol", () => {
      const { getTick } = useMarketStore.getState();
      expect(getTick("UNKNOWN")).toBeUndefined();
    });
  });

  describe("addToWatchlist", () => {
    it("should add symbol to watchlist", () => {
      const { addToWatchlist } = useMarketStore.getState();

      addToWatchlist("RELIANCE");

      const state = useMarketStore.getState();
      expect(state.watchlist.has("RELIANCE")).toBe(true);
    });

    it("should handle adding duplicate symbol", () => {
      const { addToWatchlist } = useMarketStore.getState();

      addToWatchlist("TCS");
      addToWatchlist("TCS");

      const state = useMarketStore.getState();
      expect(state.watchlist.size).toBe(1);
    });

    it("should add multiple symbols", () => {
      const { addToWatchlist } = useMarketStore.getState();

      addToWatchlist("RELIANCE");
      addToWatchlist("TCS");
      addToWatchlist("INFY");

      const state = useMarketStore.getState();
      expect(state.watchlist.size).toBe(3);
    });
  });

  describe("removeFromWatchlist", () => {
    it("should remove symbol from watchlist", () => {
      const { addToWatchlist, removeFromWatchlist } = useMarketStore.getState();

      addToWatchlist("RELIANCE");
      addToWatchlist("TCS");
      removeFromWatchlist("RELIANCE");

      const state = useMarketStore.getState();
      expect(state.watchlist.has("RELIANCE")).toBe(false);
      expect(state.watchlist.has("TCS")).toBe(true);
    });

    it("should handle removing non-existing symbol", () => {
      const { removeFromWatchlist } = useMarketStore.getState();

      expect(() => removeFromWatchlist("UNKNOWN")).not.toThrow();
    });
  });

  describe("integration scenarios", () => {
    it("should handle real-time market data flow", () => {
      const { addToWatchlist, updateTick, setCandles, updateCandle } =
        useMarketStore.getState();

      // Subscribe to symbol
      addToWatchlist("RELIANCE");

      // Receive historical candles
      setCandles("RELIANCE", [
        { time: 1000, open: 2500, high: 2550, low: 2490, close: 2520 },
        { time: 2000, open: 2520, high: 2580, low: 2510, close: 2560 },
      ]);

      // Receive live ticks
      updateTick({ symbol: "RELIANCE", ltp: 256500, volume: 10000, timestamp: Date.now() });

      // Update current candle
      updateCandle("RELIANCE", {
        time: 2000,
        open: 2520,
        high: 2590,
        low: 2510,
        close: 2565,
      });

      const state = useMarketStore.getState();
      expect(state.watchlist.has("RELIANCE")).toBe(true);
      expect(state.ticks.get("RELIANCE")?.ltp).toBe(256500);
      expect(state.candles.get("RELIANCE")?.[1].close).toBe(2565);
    });
  });
});
