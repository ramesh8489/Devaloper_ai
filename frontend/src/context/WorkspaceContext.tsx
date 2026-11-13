import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { aiApi, projectsApi } from "../services/apiClient";
import type { AIModel, Project } from "../types/api";
import { useAuth } from "./AuthContext";

interface WorkspaceContextValue {
  projects: Project[];
  selectedProjectId: string;
  setSelectedProjectId: (id: string) => void;
  models: AIModel[];
  selectedModelId: string;
  setSelectedModelId: (id: string) => void;
  globalSearch: string;
  setGlobalSearch: (q: string) => void;
  refreshWorkspaceRefs: () => Promise<void>;
}

export const WorkspaceContext = createContext<WorkspaceContextValue | null>(null);

export const WorkspaceProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user } = useAuth();
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedProjectId, setSelectedProjectId] = useState<string>("");
  const [models, setModels] = useState<AIModel[]>([]);
  const [selectedModelId, setSelectedModelId] = useState<string>("");
  const [globalSearch, setGlobalSearch] = useState<string>("");

  const refreshWorkspaceRefs = useCallback(async () => {
    if (!user) {
      setProjects([]);
      setModels([]);
      return;
    }
    try {
      const [projList, modelList] = await Promise.all([
        projectsApi.list(),
        aiApi.listModels(),
      ]);
      setProjects(projList);
      setSelectedProjectId((prev) =>
        prev && projList.some((p) => p.id === prev) ? prev : projList[0]?.id ?? ""
      );
      setModels(modelList);
      setSelectedModelId((prev) =>
        prev && modelList.some((m) => m.id === prev) ? prev : modelList[0]?.id ?? ""
      );
    } catch {
      // Errors surfaced at page level where user initiates action
    }
  }, [user]);

  useEffect(() => {
    void refreshWorkspaceRefs();
  }, [refreshWorkspaceRefs]);

  return (
    <WorkspaceContext.Provider
      value={{
        projects,
        selectedProjectId,
        setSelectedProjectId,
        models,
        selectedModelId,
        setSelectedModelId,
        globalSearch,
        setGlobalSearch,
        refreshWorkspaceRefs,
      }}
    >
      {children}
    </WorkspaceContext.Provider>
  );
};

export function useWorkspaceRefs(): WorkspaceContextValue {
  const ctx = useContext(WorkspaceContext);
  if (!ctx) throw new Error("useWorkspaceRefs must be used inside WorkspaceProvider");
  return ctx;
}

