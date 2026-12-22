export type ExecutionMode = "demo" | "live";

export interface IntegrationState {
  configured: boolean;
  reachable: boolean;
  operational: boolean;
  detail: string;
}

export interface SystemStatusResponse {
  service: {
    name: string;
    version: string;
    status: "running";
    execution_mode: ExecutionMode;
  };
  configuration: {
    valid: boolean;
    issues: string[];
  };
  integrations: {
    database: IntegrationState & { engine: string };
    irys: IntegrationState & { mode: string };
    llm_provider: IntegrationState & { provider: string };
    storage?: {
      configured: boolean;
      operational: boolean;
      backend: string;
      detail: string;
    };
  };
  timestamp: string;
}
