"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { ProfileSummary } from "@/lib/types";

interface ProfileContextValue {
  profiles: ProfileSummary[];
  activeProfileId: number | null;
  activeProfileSummary: ProfileSummary | null;
  loadingProfiles: boolean;
  setActiveProfileId: (id: number | null) => void;
  refreshProfiles: (selectId?: number) => Promise<void>;
}

const ProfileContext = createContext<ProfileContextValue>({
  profiles: [],
  activeProfileId: null,
  activeProfileSummary: null,
  loadingProfiles: true,
  setActiveProfileId: () => {},
  refreshProfiles: async () => {},
});

const STORAGE_KEY = "founderreach_active_profile_id";

export function ProfileProvider({ children }: { children: React.ReactNode }) {
  const [profiles, setProfiles] = useState<ProfileSummary[]>([]);
  const [activeProfileId, setActiveProfileIdState] = useState<number | null>(null);
  const [loadingProfiles, setLoadingProfiles] = useState(true);

  const setActiveProfileId = useCallback((id: number | null) => {
    setActiveProfileIdState(id);
    try {
      if (id === null) {
        window.localStorage.removeItem(STORAGE_KEY);
      } else {
        window.localStorage.setItem(STORAGE_KEY, String(id));
      }
    } catch {
      // ignore storage errors
    }
  }, []);

  const refreshProfiles = useCallback(
    async (selectId?: number) => {
      setLoadingProfiles(true);
      try {
        const list = await api.listProfiles();
        setProfiles(list);
        if (selectId !== undefined) {
          setActiveProfileId(selectId);
        } else {
          let stored: number | null = null;
          try {
            const raw = window.localStorage.getItem(STORAGE_KEY);
            if (raw) stored = Number(raw);
          } catch {
            stored = null;
          }
          if (stored && list.some((p) => p.id === stored)) {
            setActiveProfileIdState(stored);
          } else if (list.length > 0) {
            setActiveProfileId(list[0].id);
          } else {
            setActiveProfileId(null);
          }
        }
      } catch {
        // Backend may be starting up; pages show specific errors
      } finally {
        setLoadingProfiles(false);
      }
    },
    [setActiveProfileId]
  );

  useEffect(() => {
    void refreshProfiles();
  }, [refreshProfiles]);

  const activeProfileSummary =
    profiles.find((p) => p.id === activeProfileId) ?? null;

  return (
    <ProfileContext.Provider
      value={{
        profiles,
        activeProfileId,
        activeProfileSummary,
        loadingProfiles,
        setActiveProfileId,
        refreshProfiles,
      }}
    >
      {children}
    </ProfileContext.Provider>
  );
}

export function useProfileContext() {
  return useContext(ProfileContext);
}
