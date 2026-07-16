import React from 'react';
import Header from './Layout/Header';
import PageLayout from './Layout/PageLayout';
import { FileContextProvider } from '../context/UsersFiles';
import UserCredentialsWrapper from '../context/UserCredentials';
import AlertContextWrapper from '../context/Alert';
import { MessageContextWrapper } from '../context/UserMessages';

const Workbench: React.FunctionComponent = () => {
  return (
    <UserCredentialsWrapper>
      <FileContextProvider>
        <MessageContextWrapper>
          <AlertContextWrapper>
            <Header navigationLabel='主页面' navigationPath='/' />
            <PageLayout />
          </AlertContextWrapper>
        </MessageContextWrapper>
      </FileContextProvider>
    </UserCredentialsWrapper>
  );
};

export default Workbench;
