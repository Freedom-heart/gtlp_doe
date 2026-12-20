% 设置图像文件所在的路径
path = '.\20241014';  % 替换为你的实际路径
filePattern = fullfile(path, '*.bmp');  % 获取所有bmp文件
bmpFiles = dir(filePattern);

for k = 1:length(bmpFiles)
    % 获取当前文件的完整路径
    baseFileName = bmpFiles(k).name;
    fullFileName = fullfile(path, baseFileName);
    
    % 读取图像
    I = double(imread(fullFileName));
    
    % 对图像进行kron运算
    I_new = uint8(kron(I, ones(2,2)));
    
    % 保存图像，替换原文件
    imwrite(I_new, fullFileName);
    
    % 输出处理信息
    fprintf('Processed and saved: %s\n', fullFileName);
end