import { useCallback, useEffect, useMemo, useState } from 'react';
import { Button, Typography } from '@neo4j-ndl/react';
import Chatbot from './ChatBot/Chatbot';
import ConnectionModal from './Popups/ConnectionModal/ConnectionModal';
import { useCredentials } from '../context/UserCredentials';
import { useMessageContext } from '../context/UserMessages';
import { useFileContext } from '../context/UsersFiles';
import { clearChatAPI } from '../services/QnaAPI';
import { envConnectionAPI } from '../services/ConnectAPI';
import { healthStatus } from '../services/HealthStatus';
import { createDefaultFormData } from '../API/Index';
import { connectionState, UserCredentials } from '../types';
import { getDateTime, getIsLoading, fetchAndStoreEmbeddingSettings } from '../utils/Utils';
import { chatModeLables } from '../utils/Constants';
import { showErrorToast } from '../utils/Toasts';
import Header from './Layout/Header';

const suggestions = ['云冈38窟主要内容', '罗睺罗因缘故事', '释迦多宝并坐像', '北魏佛教艺术特点', '第20窟介绍'];

const previewList = (value: unknown, count: number, separator: string) =>
  (Array.isArray(value) ? value.slice(0, count).join(separator) : '');

const MainChatPage: React.FC = () => {
  const {
    connectionStatus,
    setConnectionStatus,
    setUserCredentials,
    setShowDisconnectButton,
    setIsBackendConnected,
    setGdsActive,
    setIsReadOnlyUser,
    setIsGCSActive,
  } = useCredentials();
  const { messages, setMessages, clearHistoryData, setClearHistoryData, isDeleteChatLoading, setIsDeleteChatLoading } =
    useMessageContext();
  const { model, chatModes, filesData } = useFileContext();
  const [openConnection, setOpenConnection] = useState<connectionState>({
    openPopUp: false,
    chunksExists: false,
    vectorIndexMisMatch: false,
    chunksExistsWithDifferentDimension: false,
  });
  const [suggestedQuestion, setSuggestedQuestion] = useState('');

  const completedFiles = useMemo(() => filesData.filter((file) => file.status === 'Completed'), [filesData]);
  const latestAssistantMode = useMemo(() => {
    const latest = [...messages].reverse().find((message) => message.user === 'chatbot');
    if (!latest) {
      return undefined;
    }
    return latest.modes?.[latest.currentMode] ?? latest.modes?.[Object.keys(latest.modes ?? {})[0]];
  }, [messages]);

  const initialiseConnection = useCallback(async () => {
    try {
      const health = await healthStatus();
      setIsBackendConnected(Boolean(health.data.healthy));
    } catch {
      setIsBackendConnected(false);
    }

    try {
      const backendApiResponse = await envConnectionAPI();
      const connectionData = backendApiResponse.data;
      if (connectionData.data && connectionData.status === 'Success') {
        const credentials: UserCredentials = {
          uri: connectionData.data.uri,
          isReadonlyUser: !connectionData.data.write_access,
          isgdsActive: connectionData.data.gds_status,
          isGCSActive: connectionData.data.gcs_file_cache === 'True',
          chunksTobeProcess: Number(connectionData.data.chunk_to_be_created),
          email: '',
          connection: 'backendApi',
          database: connectionData.data.database,
        };
        setUserCredentials(credentials);
        createDefaultFormData({ uri: credentials.uri, email: credentials.email ?? '', database: credentials.database });
        setGdsActive(Boolean(credentials.isgdsActive));
        setIsGCSActive(Boolean(credentials.isGCSActive));
        setIsReadOnlyUser(Boolean(credentials.isReadonlyUser));
        setConnectionStatus(Boolean(connectionData.data.graph_connection));
        setShowDisconnectButton(false);
        if (credentials.uri) {
          await fetchAndStoreEmbeddingSettings(credentials.uri, credentials.email ?? '');
        }
        return;
      }

      const storedCredentials = localStorage.getItem('neo4j.connection');
      if (storedCredentials) {
        const credentials = JSON.parse(storedCredentials) as UserCredentials;
        credentials.password = credentials.password ? atob(credentials.password) : credentials.password;
        setUserCredentials(credentials);
        createDefaultFormData(credentials);
        setGdsActive(Boolean(credentials.isgdsActive));
        setIsGCSActive(Boolean(credentials.isGCSActive));
        setConnectionStatus(Boolean(credentials.connection === 'connectAPI'));
        setShowDisconnectButton(true);
        if (credentials.isReadonlyUser !== undefined) {
          setIsReadOnlyUser(Boolean(credentials.isReadonlyUser));
        }
        if (credentials.uri) {
          await fetchAndStoreEmbeddingSettings(credentials.uri, credentials.email ?? '');
        }
      }
    } catch (error) {
      if (error instanceof Error) {
        showErrorToast(error.message);
      }
    }
  }, [
    setConnectionStatus,
    setGdsActive,
    setIsBackendConnected,
    setIsGCSActive,
    setIsReadOnlyUser,
    setShowDisconnectButton,
    setUserCredentials,
  ]);

  useEffect(() => {
    initialiseConnection();
  }, [initialiseConnection]);

  const deleteOnClick = useCallback(async () => {
    try {
      setClearHistoryData(true);
      setIsDeleteChatLoading(true);
      const response = await clearChatAPI(sessionStorage.getItem('session_id') ?? '');
      setIsDeleteChatLoading(false);
      if (response.data.status === 'Success') {
        setMessages([
          {
            datetime: getDateTime(),
            id: 2,
            modes: {
              [chatModeLables['graph+vector+fulltext']]: {
                message: '你好，我是云冈文化遗产助手。你可以向我询问云冈石窟的历史、造像、文献与空间知识。',
              },
            },
            user: 'chatbot',
            currentMode: chatModeLables['graph+vector+fulltext'],
          },
        ]);
      } else {
        setClearHistoryData(false);
      }
    } catch (error) {
      setIsDeleteChatLoading(false);
      setClearHistoryData(false);
      showErrorToast(error instanceof Error ? error.message : '清除对话失败');
    }
  }, [setClearHistoryData, setIsDeleteChatLoading, setMessages]);

  return (
    <div className='yungang-chat-home'>
      <Header setOpenConnection={setOpenConnection} navigationLabel='工作台' navigationPath='/workbench' />

      <main className='yungang-chat-shell'>
        <div className='yungang-sidebar-card'>
          <Button className='yungang-new-chat-btn' onClick={deleteOnClick} isDisabled={getIsLoading(messages)}>
            新建对话
          </Button>
          <div className='yungang-sidebar-section yungang-history-section'>
            <span>对话历史</span>
            <button>云冈石窟第20窟的主要...</button>
            <button>昙曜五窟的开凿背景是...</button>
            <button>云冈石窟的艺术特色有...</button>
            <button>北魏时期的佛教文化中...</button>
            <button className='yungang-history-more'>查看更多</button>
          </div>
        </div>

        <section className='yungang-chat-center'>
          <div className='yungang-chat-welcome'>
            <span className='yungang-chat-kicker'>Museum AI Assistant</span>
            <Typography variant='h1' className='yungang-chat-title'>
              你好，我是云冈文化遗产助手
            </Typography>
            <Typography variant='body-medium' className='yungang-chat-subtitle'>
              我可以帮助你了解云冈石窟的历史、艺术、造像、佛教文化与文献资料。
            </Typography>
            <div className='yungang-suggestion-row'>
              {suggestions.map((suggestion) => (
                <button key={suggestion} type='button' onClick={() => setSuggestedQuestion(suggestion)}>
                  {suggestion}
                </button>
              ))}
            </div>
          </div>
          <div className='yungang-chat-card'>
            <Chatbot
              isFullScreen
              messages={messages}
              setMessages={setMessages}
              clear={clearHistoryData}
              isLoading={getIsLoading(messages)}
              connectionStatus={connectionStatus}
              isDeleteChatLoading={isDeleteChatLoading}
              suggestedQuestion={suggestedQuestion}
              documentNames={completedFiles.length ? completedFiles.map((file) => file.name) : undefined}
            />
          </div>
        </section>

        <aside className='yungang-knowledge-panel'>
          <div className='yungang-panel-card'>
            <div className='yungang-panel-header'>
              <Typography variant='h5'>Knowledge Panel</Typography>
            </div>
            <div className='yungang-panel-section'>
              <span>当前模型</span>
              <strong>{model}</strong>
            </div>
            <div className='yungang-panel-section'>
              <span>检索模式</span>
              <strong>{chatModes[0] ?? chatModeLables['graph+vector+fulltext']}</strong>
            </div>
            <div className='yungang-panel-section'>
              <span>已完成文献</span>
              <strong>{completedFiles.length}</strong>
            </div>
            <div className='yungang-panel-section'>
              <span>参考来源</span>
              <p>{previewList(latestAssistantMode?.sources, 3, '；') || '等待回答后显示引用来源'}</p>
            </div>
            <div className='yungang-panel-section'>
              <span>知识图谱节点</span>
              <p>{previewList(latestAssistantMode?.entities, 6, '、') || '回答详情中可查看实体、关系与 Chunk'}</p>
            </div>
          </div>
        </aside>
      </main>

      <ConnectionModal
        open={openConnection.openPopUp && !connectionStatus}
        setOpenConnection={setOpenConnection}
        setConnectionStatus={setConnectionStatus}
        isVectorIndexMatch={false}
        chunksExistsWithoutEmbedding={false}
        chunksExistsWithDifferentEmbedding={false}
        onSuccess={() => {
          setConnectionStatus(true);
          setOpenConnection((prev) => ({ ...prev, openPopUp: false }));
        }}
        isChatOnly={true}
      />
    </div>
  );
};

export default MainChatPage;
