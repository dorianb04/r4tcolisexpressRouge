import type { IAuthService } from './IAuthService';
import { RayfinAuthService } from './RayfinAuthService';
import { initRayfinClient } from './rayfinClient';

export async function bootstrapAuth(): Promise<IAuthService> {
  const apiUrl = import.meta.env.VITE_RAYFIN_API_URL || '';
  const publishableKey = import.meta.env.VITE_RAYFIN_PUBLISHABLE_KEY;

  const client = await initRayfinClient({
    baseUrl: apiUrl,
    publishableKey: publishableKey ?? '',
    localDev: false,
    runtimeConfig: {
      workspaceId: import.meta.env.VITE_FABRIC_WORKSPACE_ID,
      itemId: import.meta.env.VITE_FABRIC_ITEM_ID,
      portalUrl: import.meta.env.VITE_FABRIC_PORTAL_URL,
      tenantId: import.meta.env.VITE_FABRIC_TENANT_ID,
    },
  });

  const {
    workspaceId,
    itemId: projectId,
    portalUrl: fabricPortalUrl,
    tenantId,
  } = client.runtimeConfig ?? {};

  if (!workspaceId || !projectId || !fabricPortalUrl) {
    throw new Error(
      'Missing required Fabric config. Set VITE_FABRIC_WORKSPACE_ID, VITE_FABRIC_ITEM_ID, and VITE_FABRIC_PORTAL_URL.'
    );
  }

  return new RayfinAuthService(client, {
    workspaceId,
    projectId,
    fabricPortalUrl,
    tenantId,
    returnOrigin: window.location.origin,
  });
}
