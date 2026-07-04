import { useState } from 'react';
import { v4 as uuidv4 } from 'uuid';

import dropzoneLogo from '../../../assets/images/dropzone.svg';
import { useFileContext } from '../../../context/UsersFiles';
import { CustomFile, CustomFileBase } from '../../../types';
import { getEmbeddingModel } from '../../../utils/EmbeddingConfigUtils';
import { showErrorToast, showSuccessToast } from '../../../utils/Toasts';
import CustomButton from '../../UI/CustomButton';
import { registerLocalProjectFiles } from '../../../services/LocalProjectFiles';

type Props = {
  isLargeDesktop?: boolean;
  isDisabled?: boolean;
};

const ProjectFilesButton: React.FC<Props> = ({ isLargeDesktop = true, isDisabled = false }) => {
  const { setFilesData, model } = useFileContext();
  const [isLoading, setIsLoading] = useState(false);

  const registerProjectFiles = async () => {
    if (isLoading) {
      return;
    }
    setIsLoading(true);
    try {
      const response = await registerLocalProjectFiles(model);
      if (response.data.status === 'Failed') {
        throw new Error(response.data.message || response.data.error);
      }
      const defaultValues: CustomFileBase = {
        processingTotalTime: 0,
        status: 'New',
        nodesCount: 0,
        relationshipsCount: 0,
        model,
        fileSource: 'project file',
        uploadProgress: 100,
        processingProgress: undefined,
        retryOptionStatus: false,
        retryOption: '',
        chunkNodeCount: 0,
        chunkRelCount: 0,
        entityNodeCount: 0,
        entityEntityRelCount: 0,
        communityNodeCount: 0,
        communityRelCount: 0,
        createdAt: new Date(),
        token_usage: 0,
        embedding_model: getEmbeddingModel(),
      };
      const localFiles = response.data.data ?? [];
      setFilesData((previousFiles) => {
        const copiedFilesData: CustomFile[] = [...previousFiles];
        localFiles.forEach((item: any) => {
          const filedataIndex = copiedFilesData.findIndex((filedataitem) => filedataitem?.name === item?.fileName);
          const nextFile = {
            name: item.fileName,
            type: String(item.fileType || '').toUpperCase(),
            size: item.fileSize,
            id: filedataIndex === -1 ? uuidv4() : copiedFilesData[filedataIndex].id,
            ...defaultValues,
          };
          if (filedataIndex === -1) {
            copiedFilesData.unshift(nextFile);
          } else {
            copiedFilesData.splice(filedataIndex, 1);
            copiedFilesData.unshift(nextFile);
          }
        });
        return copiedFilesData;
      });
      showSuccessToast(response.data.message || `Registered ${localFiles.length} local file(s)`);
    } catch (error) {
      showErrorToast(error instanceof Error ? error.message : 'Unable to register local project files');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <CustomButton
      title={isLargeDesktop ? (isLoading ? 'Loading Project Files' : 'Project Files') : ''}
      openModal={registerProjectFiles}
      logo={dropzoneLogo}
      wrapperclassName=''
      className={!isLargeDesktop ? 'widthunset' : ''}
      isDisabled={isDisabled || isLoading}
    />
  );
};

export default ProjectFilesButton;
