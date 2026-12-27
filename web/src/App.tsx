import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider } from "./auth/AuthContext";
import { AppShell } from "./components/AppShell";
import { ProtectedRoute } from "./components/ProtectedRoute";
import { LoginPage } from "./pages/LoginPage";
import { PlatformOverviewPage } from "./pages/PlatformOverviewPage";
import { TenantDirectoryPage } from "./pages/TenantDirectoryPage";
import { TenantDetailPage } from "./pages/TenantDetailPage";
import { TenantWorkspacePage } from "./pages/TenantWorkspacePage";
import { DormitoryManagementPage } from "./pages/DormitoryManagementPage";
import { FinanceReconciliationPage } from "./pages/FinanceReconciliationPage";
import { DeviceManagementPage } from "./pages/DeviceManagementPage";
import { PropertyAssetsPage } from "./pages/PropertyAssetsPage";
import { PeopleContractsPage } from "./pages/PeopleContractsPage";
import { UtilitiesBroadbandPage } from "./pages/UtilitiesBroadbandPage";
import { FinanceOperationsPage } from "./pages/FinanceOperationsPage";
import { AccessControlPage } from "./pages/AccessControlPage";

export default function App() {
  return <AuthProvider><BrowserRouter><Routes>
    <Route path="/login" element={<LoginPage/>}/>
    <Route path="/platform" element={<ProtectedRoute kind="platform"><AppShell kind="platform"/></ProtectedRoute>}>
      <Route index element={<PlatformOverviewPage/>}/>
      <Route path="tenants" element={<TenantDirectoryPage/>}/>
      <Route path="tenants/:tenantId" element={<TenantDetailPage/>}/>
    </Route>
    <Route path="/tenant" element={<ProtectedRoute kind="tenant"><AppShell kind="tenant"/></ProtectedRoute>}>
      <Route index element={<TenantWorkspacePage/>}/>
      <Route path="dormitory" element={<DormitoryManagementPage/>}/>
      <Route path="finance-reconciliation" element={<FinanceReconciliationPage/>}/>
      <Route path="devices" element={<DeviceManagementPage/>}/>
      <Route path="property-assets" element={<PropertyAssetsPage/>}/>
      <Route path="people-contracts" element={<PeopleContractsPage/>}/>
      <Route path="utilities-broadband" element={<UtilitiesBroadbandPage/>}/>
      <Route path="finance-operations" element={<FinanceOperationsPage/>}/>
      <Route path="access-control" element={<AccessControlPage/>}/>
    </Route>
    <Route path="*" element={<Navigate to="/login" replace/>}/>
  </Routes></BrowserRouter></AuthProvider>;
}
