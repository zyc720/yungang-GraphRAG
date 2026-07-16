import React, { useRef, useState } from 'react';
import {
  Button,
  Dialog,
  SideNavigation,
  SpotlightTarget,
  TextLink,
  Tooltip,
  Typography,
  useMediaQuery,
} from '@neo4j-ndl/react';
import {
  ArrowRightIconOutline,
  ArrowLeftIconOutline,
  ArrowsPointingOutIconOutline,
  ChatBubbleOvalLeftEllipsisIconOutline,
  ClipboardDocumentCheckIconOutline,
  CloudArrowUpIconSolid,
  ArrowDownTrayIconOutline,
  TrashIconOutline,
} from '@neo4j-ndl/react/icons';

import { SideNavProps } from '../../types';
import Chatbot from '../ChatBot/Chatbot';
import { createPortal } from 'react-dom';
import { useMessageContext } from '../../context/UserMessages';
import { downloadClickHandler, getIsLoading } from '../../utils/Utils';
import ExpandedChatButtonContainer from '../ChatBot/ExpandedChatButtonContainer';
import { APP_SOURCES, tooltips } from '../../utils/Constants';
import ChatModeToggle from '../ChatBot/ChatModeToggle';
import { RiChatSettingsLine } from 'react-icons/ri';
import { IconButtonWithToolTip } from '../UI/IconButtonToolTip';
import GCSButton from '../DataSources/GCS/GCSButton';
import S3Component from '../DataSources/AWS/S3Bucket';
import WebButton from '../DataSources/Web/WebButton';
import DropZoneForSmallLayouts from '../DataSources/Local/DropZoneForSmallLayouts';
import ProjectFilesButton from '../DataSources/Local/ProjectFilesButton';
import { useCredentials } from '../../context/UserCredentials';
import TooltipWrapper from '../UI/TipWrapper';
import { useFileContext } from '../../context/UsersFiles';
import {
  cancelYungangRagQualityEvalTask,
  getYungangRagQualityEvalTask,
  runYungangRagQualityEval,
  YungangRagQualityEvalResponse,
  YungangRagQualityEvalTask,
} from '../../services/YungangRagQualityEval';

const SideNav: React.FC<SideNavProps> = ({
  position,
  toggleDrawer,
  isExpanded,
  showChatControls = true,
  deleteOnClick,
  setShowDrawerChatbot,
  setIsRightExpanded,
  messages,
  clearHistoryData,
  toggleGCSModal,
  toggleGenericModal,
  toggles3Modal,
  setIsleftExpanded,
}) => {
  const [isChatModalOpen, setIsChatModalOpen] = useState(false);
  const [isFullScreen, setIsFullScreen] = useState(false);
  const [isEvalModalOpen, setIsEvalModalOpen] = useState(false);
  const [isEvalLoading, setIsEvalLoading] = useState(false);
  const [isEvalCanceling, setIsEvalCanceling] = useState(false);
  const [evalResult, setEvalResult] = useState<YungangRagQualityEvalResponse | null>(null);
  const [evalTask, setEvalTask] = useState<YungangRagQualityEvalTask | null>(null);
  const [evalError, setEvalError] = useState('');
  const { setMessages, isDeleteChatLoading } = useMessageContext();
  const [showChatMode, setShowChatMode] = useState<boolean>(false);
  const isLargeDesktop = useMediaQuery(`(min-width:1440px )`);
  const { connectionStatus } = useCredentials();
  const { model, chatModes } = useFileContext();
  const downloadLinkRef = useRef<HTMLAnchorElement>(null);
  const evalDownloadLinkRef = useRef<HTMLAnchorElement>(null);
  const anchorMenuRef = useRef<HTMLAnchorElement>(null);

  const handleExpandClick = () => {
    setIsChatModalOpen(true);
    setIsFullScreen(true);
    if (setShowDrawerChatbot && setIsRightExpanded) {
      setShowDrawerChatbot(false);
      setIsRightExpanded(false);
    }
  };
  const handleShrinkClick = () => {
    setIsChatModalOpen(false);
    setIsFullScreen(false);
    if (setShowDrawerChatbot && setIsRightExpanded && isLargeDesktop) {
      setShowDrawerChatbot(true);
      setIsRightExpanded(true);
    }
  };
  const handleClick = () => {
    if (!isLargeDesktop && position === 'right') {
      setIsChatModalOpen(true);
      setIsFullScreen(true);
    } else if (!isLargeDesktop && position === 'left') {
      setIsleftExpanded && setIsleftExpanded(false);
    } else {
      toggleDrawer();
    }
  };

  const handleRunRagQualityEval = async () => {
    setIsEvalModalOpen(true);
    setIsEvalLoading(true);
    setEvalResult(null);
    setEvalTask(null);
    setEvalError('');
    setIsEvalCanceling(false);
    if (!connectionStatus) {
      setEvalError('请先连接到 Neo4j 后再进行评测。');
      setIsEvalLoading(false);
      return;
    }
    try {
      const selectedMode = chatModes[0] ?? 'graph+vector+fulltext';
      const response = await runYungangRagQualityEval(model, selectedMode);
      const task = response.data.data;
      if (response.data.status === 'Success' && task?.task_id) {
        setEvalTask(task);
        if (task.status === 'completed' && task.result) {
          setEvalResult(task.result);
          setIsEvalLoading(false);
          return;
        }
        if (task.status === 'failed') {
          setEvalError(task.error || '评测任务失败。重启后端后可重新评测。');
          setIsEvalLoading(false);
          return;
        }
        if (task.status === 'canceled') {
          setEvalError('评测已终止。');
          setIsEvalLoading(false);
          setIsEvalCanceling(false);
          return;
        }
        pollYungangRagQualityEval(task.task_id);
      } else {
        setEvalError(response.data.error || response.data.message || '评测失败');
        setIsEvalLoading(false);
      }
    } catch (error) {
      setEvalError(error instanceof Error ? error.message : '评测请求失败');
      setIsEvalLoading(false);
    }
  };

  const pollYungangRagQualityEval = (taskId: string) => {
    const poll = async () => {
      try {
        const response = await getYungangRagQualityEvalTask(taskId);
        const task = response.data.data;
        if (response.data.status !== 'Success' || !task) {
          setEvalError(response.data.error || response.data.message || '读取评测任务失败');
          setIsEvalLoading(false);
          return;
        }
        setEvalTask(task);
        if (task.status === 'completed' && task.result) {
          setEvalResult(task.result);
          setIsEvalLoading(false);
          return;
        }
        if (task.status === 'failed') {
          setEvalError(task.error || '评测任务失败');
          setIsEvalLoading(false);
          setIsEvalCanceling(false);
          return;
        }
        if (task.status === 'canceled') {
          setEvalError('评测已终止。');
          setIsEvalLoading(false);
          setIsEvalCanceling(false);
          return;
        }
        window.setTimeout(poll, 3000);
      } catch (error) {
        setEvalError(error instanceof Error ? error.message : '读取评测进度失败');
        setIsEvalLoading(false);
      }
    };
    window.setTimeout(poll, 1000);
  };

  const handleCancelRagQualityEval = async () => {
    if (!evalTask?.task_id || isEvalCanceling) {
      return;
    }
    setIsEvalCanceling(true);
    setEvalError('');
    try {
      const response = await cancelYungangRagQualityEvalTask(evalTask.task_id);
      const task = response.data.data;
      if (response.data.status !== 'Success' || !task) {
        setEvalError(response.data.error || response.data.message || '终止评测失败');
        setIsEvalCanceling(false);
        return;
      }
      setEvalTask(task);
      if (task.status === 'canceled') {
        setEvalError('评测已终止。');
        setIsEvalLoading(false);
        setIsEvalCanceling(false);
        return;
      }
      pollYungangRagQualityEval(task.task_id);
    } catch (error) {
      setEvalError(error instanceof Error ? error.message : '终止评测失败');
      setIsEvalCanceling(false);
    }
  };

  const metricLabels: Record<string, string> = {
    overall_score: '综合得分',
    faithfulness: '忠实度',
    answer_relevancy: '答案相关性',
    context_entity_recall: '上下文实体召回',
    semantic_score: '语义相似度',
    rouge_score: 'ROUGE',
  };

  const formatMetric = (value: number | string) => {
    return typeof value === 'number' ? value.toFixed(4) : value;
  };

  const renderDataSourceItems = () => {
    const dataSourceItems = [];

    if (!isLargeDesktop && position === 'left') {
      dataSourceItems.push(
        <SpotlightTarget id='dropzone' indicatorVariant='point' indicatorPlacement='middle-right'>
          <SideNavigation.Item
            key='local'
            icon={
              <TooltipWrapper tooltip='本地文件' placement='right'>
                <DropZoneForSmallLayouts />
              </TooltipWrapper>
            }
          />
        </SpotlightTarget>
      );
      dataSourceItems.push(
        <SideNavigation.Item
          key='project-files'
          icon={
            <TooltipWrapper tooltip='项目文件' placement='right'>
              <ProjectFilesButton isLargeDesktop={false} isDisabled={!connectionStatus} />
            </TooltipWrapper>
          }
        />
      );

      if (APP_SOURCES.includes('gcs') && position === 'left') {
        dataSourceItems.push(
          <SideNavigation.Item
            key='gcs'
            icon={
              <TooltipWrapper tooltip='GCS 文件' placement='right'>
                <GCSButton isLargeDesktop={false} openModal={toggleGCSModal} isDisabled={!connectionStatus}></GCSButton>
              </TooltipWrapper>
            }
          />
        );
      }

      if (APP_SOURCES.includes('s3') && position === 'left') {
        dataSourceItems.push(
          <SideNavigation.Item
            key='s3'
            icon={
              <TooltipWrapper tooltip='S3 文件' placement='right'>
                <S3Component
                  isLargeDesktop={false}
                  openModal={toggles3Modal}
                  isDisabled={!connectionStatus}
                ></S3Component>
              </TooltipWrapper>
            }
          />
        );
      }

      if (APP_SOURCES.includes('web') && position === 'left') {
        dataSourceItems.push(
          <SideNavigation.Item
            key='web'
            icon={
              <TooltipWrapper tooltip='网络来源' placement='right'>
                <WebButton
                  isLargeDesktop={false}
                  openModal={toggleGenericModal}
                  isDisabled={!connectionStatus}
                ></WebButton>
              </TooltipWrapper>
            }
          />
        );
      }
    }
    return dataSourceItems;
  };

  return (
    <div className='sidenav-container'>
      <SideNavigation hasIconMenu={true} isExpanded={false} position={position}>
        <SideNavigation.List>
          {isExpanded && isLargeDesktop && (
            <SideNavigation.Item
              htmlAttributes={{ onClick: handleClick }}
              icon={
                position === 'left' ? (
                  <ArrowLeftIconOutline className='n-size-token-7' />
                ) : (
                  <ArrowRightIconOutline className='n-size-token-7' />
                )
              }
            />
          )}
          {!isExpanded && position === 'left' && isLargeDesktop && (
            <SideNavigation.Item
              htmlAttributes={{ onClick: handleClick }}
              icon={
                <TooltipWrapper tooltip={tooltips.sources} placement='right'>
                  <CloudArrowUpIconSolid className='n-size-token-7' />
                </TooltipWrapper>
              }
            />
          )}

          {position === 'right' && !isExpanded && (
            <>
              {showChatControls && (
                <SpotlightTarget id='chatbtn' indicatorVariant='point' indicatorPlacement='middle-left'>
                  <SideNavigation.Item
                    htmlAttributes={{ onClick: handleClick }}
                    icon={
                      <TooltipWrapper tooltip={tooltips.chat} placement='left'>
                        <ChatBubbleOvalLeftEllipsisIconOutline className='n-size-token-7' />
                      </TooltipWrapper>
                    }
                  />
                </SpotlightTarget>
              )}
              <SideNavigation.Item
                htmlAttributes={{ onClick: handleRunRagQualityEval }}
                icon={
                  <TooltipWrapper tooltip='RAG 系统质量评测' placement='left'>
                    <ClipboardDocumentCheckIconOutline className='n-size-token-7' />
                  </TooltipWrapper>
                }
              />
            </>
          )}
          {renderDataSourceItems()}
          {position === 'right' && isExpanded && (
            <>
              <Tooltip type='simple' placement={'left'}>
                <SideNavigation.Item
                  htmlAttributes={{ onClick: handleRunRagQualityEval }}
                  icon={
                    <>
                      <Tooltip.Trigger>
                        <ClipboardDocumentCheckIconOutline className='n-size-token-7' />
                      </Tooltip.Trigger>
                      <Tooltip.Content>RAG 系统质量评测</Tooltip.Content>
                    </>
                  }
                />
              </Tooltip>
              {showChatControls && (
                <>
                  <Tooltip type='simple' placement={'left'}>
                    <SideNavigation.Item
                      htmlAttributes={{ onClick: deleteOnClick }}
                      icon={
                        <>
                          <Tooltip.Trigger>
                            <TrashIconOutline className='n-size-token-7' />
                          </Tooltip.Trigger>
                          <Tooltip.Content>{tooltips.clearChat}</Tooltip.Content>
                        </>
                      }
                    />
                  </Tooltip>
                  <Tooltip type='simple' placement={'left'}>
                    <SideNavigation.Item
                      htmlAttributes={{ onClick: handleExpandClick }}
                      icon={
                        <>
                          <Tooltip.Trigger>
                            <ArrowsPointingOutIconOutline className='n-size-token-7' />
                          </Tooltip.Trigger>
                          <Tooltip.Content>{tooltips.maximise}</Tooltip.Content>
                        </>
                      }
                    />
                  </Tooltip>
                  <Tooltip type='simple' placement={'left'}>
                    <SideNavigation.Item
                      htmlAttributes={{
                        onClick: () => {
                          downloadClickHandler(
                            { conversation: messages },
                            downloadLinkRef,
                            'graph-builder-conversation.json'
                          );
                        },
                      }}
                      icon={
                        <>
                          <Tooltip.Trigger>
                            <ArrowDownTrayIconOutline className='n-size-token-7' />
                          </Tooltip.Trigger>
                          <Tooltip.Content>
                            下载对话
                            <TextLink ref={downloadLinkRef} className='hidden!'>
                              ""
                            </TextLink>
                          </Tooltip.Content>
                        </>
                      }
                    />
                  </Tooltip>
                  {!isChatModalOpen && (
                    <SideNavigation.Item
                      ref={anchorMenuRef}
                      icon={
                        <>
                          <IconButtonWithToolTip
                            onClick={() => {
                              setShowChatMode(true);
                            }}
                            size='small'
                            placement='left'
                            clean
                            label='聊天模式'
                            text='聊天模式'
                          >
                            <RiChatSettingsLine className='n-size-token-7' />
                          </IconButtonWithToolTip>
                          <ChatModeToggle
                            open={showChatMode}
                            closeHandler={(_, reason) => {
                              if (reason.type === 'backdropClick') {
                                setShowChatMode(false);
                              }
                            }}
                            menuAnchor={anchorMenuRef}
                            isRoot={false}
                          ></ChatModeToggle>
                        </>
                      }
                    ></SideNavigation.Item>
                  )}
                </>
              )}
            </>
          )}
        </SideNavigation.List>
      </SideNavigation>
      {isChatModalOpen &&
        createPortal(
          <Dialog
            modalProps={{
              id: 'Chatbot-popup',
              className: 'n-p-token-4 n-rounded-lg h-[90%]',
            }}
            isOpen={isChatModalOpen}
            size='unset'
            hasDisabledCloseButton={true}
          >
            <Dialog.Header className='flex justify-between self-end' htmlAttributes={{ id: 'chatbot-dialog-title' }}>
              <ExpandedChatButtonContainer
                isFullScreen={isFullScreen}
                closeChatBot={handleShrinkClick}
                deleteOnClick={deleteOnClick}
                messages={messages ?? []}
              />
            </Dialog.Header>
            <Dialog.Content className='flex flex-col n-gap-token-4 w-full grow overflow-auto'>
              <Chatbot
                isFullScreen={isFullScreen}
                clear={clearHistoryData}
                messages={messages ?? []}
                setMessages={setMessages}
                isLoading={getIsLoading(messages ?? [])}
                connectionStatus={connectionStatus}
                isDeleteChatLoading={isDeleteChatLoading}
              />
            </Dialog.Content>
          </Dialog>,
          document.body
        )}
      {isEvalModalOpen &&
        createPortal(
          <Dialog
            modalProps={{
              id: 'yungang-rag-quality-eval',
              className: 'n-p-token-4 n-rounded-lg',
            }}
            isOpen={isEvalModalOpen}
            size='large'
            onClose={() => {
              if (!isEvalLoading) {
                setIsEvalModalOpen(false);
              }
            }}
          >
            <Dialog.Header>RAG 系统质量评测</Dialog.Header>
            <Dialog.Content className='n-flex n-flex-col n-gap-token-4'>
              {isEvalLoading && (
                <Typography variant='body-medium'>
                  {evalTask?.status === 'cancel_requested' || isEvalCanceling
                    ? '正在终止评测：'
                    : '正在批量评测 jsonl 中的 QA：'}
                  {evalTask?.total
                    ? ` ${evalTask.completed}/${evalTask.total}，阶段：${evalTask.phase}${
                        evalTask.current_qa_id ? `，当前：${evalTask.current_qa_id}` : ''
                      }`
                    : '任务正在启动'}
                </Typography>
              )}
              {evalError && <Typography variant='body-medium'>评测失败：{evalError}</Typography>}
              {evalResult && (
                <>
                  <div className='n-flex n-flex-wrap n-gap-token-4'>
                    <div>
                      <Typography variant='subheading-small'>样本数</Typography>
                      <Typography variant='body-medium'>
                        {evalResult.succeeded}/{evalResult.total_questions} 成功，{evalResult.failed} 失败
                      </Typography>
                    </div>
                    <div>
                      <Typography variant='subheading-small'>耗时</Typography>
                      <Typography variant='body-medium'>{evalResult.elapsed_seconds} 秒</Typography>
                    </div>
                    <div>
                      <Typography variant='subheading-small'>模式</Typography>
                      <Typography variant='body-medium'>{evalResult.mode}</Typography>
                    </div>
                  </div>
                  <div className='n-grid n-grid-cols-2 n-gap-token-3'>
                    {Object.entries(evalResult.summary)
                      .filter(([key]) => key in metricLabels || key.endsWith('_error'))
                      .map(([key, value]) => (
                        <div key={key} className='n-border n-rounded-md n-p-token-3'>
                          <Typography variant='subheading-small'>{metricLabels[key] ?? key}</Typography>
                          <Typography variant='h5'>{formatMetric(value)}</Typography>
                        </div>
                      ))}
                  </div>
                  <Typography variant='body-small'>
                    详情包含每条 QA 的问题、标准答案、生成答案、溯源上下文和各项分数，可下载后进一步分析。
                    本结果会保留到后端重启前，再次打开此页面会读取同一份评测结果。
                  </Typography>
                </>
              )}
            </Dialog.Content>
            <Dialog.Actions>
              {isEvalLoading && evalTask?.task_id && (
                <Button fill='outlined' isDisabled={isEvalCanceling} onClick={handleCancelRagQualityEval}>
                  {isEvalCanceling ? '正在终止' : '终止评测'}
                </Button>
              )}
              {evalResult && (
                <Button
                  fill='outlined'
                  onClick={() => downloadClickHandler(evalResult, evalDownloadLinkRef, 'yungang-rag-quality-eval.json')}
                >
                  下载评测详情
                </Button>
              )}
              <Button isDisabled={isEvalLoading} onClick={() => setIsEvalModalOpen(false)}>
                关闭
              </Button>
              <TextLink ref={evalDownloadLinkRef} className='hidden!'>
                ""
              </TextLink>
            </Dialog.Actions>
          </Dialog>,
          document.body
        )}
    </div>
  );
};
export default SideNav;
