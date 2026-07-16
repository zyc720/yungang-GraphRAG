import './App.css';
import '@neo4j-ndl/base/lib/neo4j-ds-styles.css';
import ThemeWrapper from './context/ThemeWrapper';
import Workbench from './components/Workbench';
import { GoogleOAuthProvider } from '@react-oauth/google';
import { APP_SOURCES } from './utils/Constants';
import ErrorBoundary from './components/UI/ErrroBoundary';
import { Toaster, SpotlightProvider } from '@neo4j-ndl/react';

const WorkbenchHome: React.FC = () => {
  return (
    <>
      {APP_SOURCES != undefined && APP_SOURCES.includes('gcs') ? (
        <ErrorBoundary>
          <GoogleOAuthProvider clientId={import.meta.env.VITE_GOOGLE_CLIENT_ID as string}>
            <ThemeWrapper>
              <SpotlightProvider>
                <Workbench />
              </SpotlightProvider>
              <Toaster />
            </ThemeWrapper>
          </GoogleOAuthProvider>
        </ErrorBoundary>
      ) : (
        <ErrorBoundary>
          <ThemeWrapper>
            <SpotlightProvider>
              <Workbench />
            </SpotlightProvider>
            <Toaster />
          </ThemeWrapper>
        </ErrorBoundary>
      )}
    </>
  );
};

export default WorkbenchHome;
