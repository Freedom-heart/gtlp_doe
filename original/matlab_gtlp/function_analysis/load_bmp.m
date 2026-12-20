function pattern = load_bmp(filename,direction)
% 读取bmp中的子图案

pitch = 0.5; % 像素大小：0.5um
I = imread(filename);
fig = figure('Position',[100 100 500 400]);
imshow(I)
% 一维切片
[x_pos,y_pos] = ginput(2);
close(fig)
if direction=='x'
    x_pos = sort(x_pos,'ascend');
    index = round(x_pos(1)):round(x_pos(2));
    pattern = I(round(mean(y_pos)),index);
else
    y_pos = sort(y_pos,'ascend');
    index = round(y_pos(1)):round(y_pos(2));
    pattern = I(index,round(mean(x_pos)));
end

end 

