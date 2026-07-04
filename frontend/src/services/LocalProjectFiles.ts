import api from '../API/Index';

export const registerLocalProjectFiles = async (model: string) => {
  const formData = new FormData();
  formData.append('model', model);
  return api.post('/local_files/register', formData, {
    headers: {
      'Content-Type': 'multipart/form-data',
    },
  });
};
