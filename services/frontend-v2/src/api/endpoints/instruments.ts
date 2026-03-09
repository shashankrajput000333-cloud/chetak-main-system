import api from "@/api/client";

export interface InstrumentSearchResult {
  symbol: string;
  name: string;
  exchange: string;
  segment: string;
  lot_size: number;
}

export const instrumentsApi = {
  search: (query: string, exchange?: string) =>
    api.get<InstrumentSearchResult[]>("/instruments/search/", {
      params: { q: query, exchange },
    }),
};
