%% load
close all
lp_filepath = '.\lp_depth\';
lp_fitpath = '.\lp_fit_files\';
lp_filename_1 = {'1023_dwl_0deg.mat','1023_dwl_15deg.mat','1023_dwl_30deg.mat',...
               '1023_dwl_45deg.mat','1023_dwl_60deg.mat','1023_dwl_75deg.mat','1023_dwl_90deg.mat',...
               '1023_dwl_105deg.mat','1023_dwl_120deg.mat','1023_dwl_135deg.mat',...
               '1023_dwl_150deg.mat','1023_dwl_165deg.mat'};
labels = {'DWL66_0deg','DWL66_15deg','DWL66_30deg','DWL66_45deg','DWL66_60deg',...
          'DWL66_75deg','DWL66_90deg','DWL66_105deg','DWL66_120deg','DWL66_135deg',...
          'DWL66_150deg','DWL66_165deg'};
colorList = parula(13);
f1 = linspace(1e-3,0.5,50);
angles = linspace(0, 165, 12); % 角度从0度到165度，每隔15度，共12个角度

a0 = zeros(11, 12);
a1 = zeros(50, 12);
idx = 1;
for i=1:length(lp_filename_1)
    lp_file = dir(fullfile(lp_filepath,lp_filename_1{i}));
    for j=1:length(lp_file)
        load(fullfile(lp_filepath,lp_file(j).name));
        load(fullfile(lp_fitpath,lp_file(j).name));
        
        mtf_fit = lp_model.mtf_fit;
        f_max = lp_model.f_max;
    
        a1(:,idx) = mtf_fit(f1);
        a0(:,idx) = mod';
        idx = idx+1;
    end
end
% 二维插值
[X, Y] = meshgrid(f1, f1);
[x, y] = pol2cart(deg2rad(angles), repmat(f1(:), 1, 12));
Z = griddata(x(:), y(:), a1(:), X, Y, 'cubic'); % 'cubic'为三次插值，也可尝试'linear'
Z_full = [
    flipud(fliplr(Z)), flipud(Z); % 左下和右下
    fliplr(Z), Z                  % 左上和右上
];
X_full = linspace(-0.5, 0.5, size(Z_full, 1));
Y_full = linspace(-0.5, 0.5, size(Z_full, 2));
[X_expanded, Y_expanded] = meshgrid(X_full, Y_full);

lp_filename_2 = {'1024_ml3_0deg.mat','1024_ml3_15deg.mat','1024_ml3_30deg.mat',...
               '1024_ml3_45deg.mat','1024_ml3_60deg.mat','1024_ml3_75deg.mat','1024_ml3_90deg.mat',...
               '1024_ml3_105deg.mat','1024_ml3_120deg.mat','1024_ml3_135deg.mat',...
               '1024_ml3_150deg.mat','1024_ml3_165deg.mat'};
labels = {'ML3_0deg','ML3_15deg','ML3_30deg','ML3_45deg','ML3_60deg',...
          'ML3_75deg','ML3_90deg','ML3_105deg','ML3_120deg','ML3_135deg',...
          'ML3_150deg','ML3_165deg'};
a0_2 = zeros(11, 12);
a1_2 = zeros(50, 12);
idx = 1;
for i=1:length(lp_filename_2)
    lp_file = dir(fullfile(lp_filepath,lp_filename_2{i}));
    for j=1:length(lp_file)
        load(fullfile(lp_filepath,lp_file(j).name));
        load(fullfile(lp_fitpath,lp_file(j).name));
        
        mtf_fit = lp_model.mtf_fit;
        f_max = lp_model.f_max;
    
        a1_2(:,idx) = mtf_fit(f1);
        a0_2(:,idx) = mod';
        idx = idx+1;
    end
end
% 二维插值
[X, Y] = meshgrid(f1, f1);
[x, y] = pol2cart(deg2rad(angles), repmat(f1(:), 1, 12));
Z_2 = griddata(x(:), y(:), a1_2(:), X, Y, 'cubic'); % 'cubic'为三次插值，也可尝试'linear'
Z_full_2 = [
    flipud(fliplr(Z_2)), flipud(Z_2); % 左下和右下
    fliplr(Z_2), Z_2                  % 左上和右上
];
X_full_2 = linspace(-0.5, 0.5, size(Z_full_2, 1));
Y_full_2 = linspace(-0.5, 0.5, size(Z_full_2, 2));
[X_expanded_2, Y_expanded_2] = meshgrid(X_full_2, Y_full_2);


% 绘制结果
figure
subplot(221)
surf(X_expanded, Y_expanded, Z_full, 'EdgeColor', 'none'); % 去除边缘线以便于观察
hcb = colorbar; % 添加色条
set(get(hcb,'Title') ,'String','MTF Value');
xlabel('f_x / µm ^{-1}');
ylabel('f_y / µm ^{-1}');
title('DWL66+');
view(2); % 设置为俯视图
xlim([-0.3,0.3]);ylim([-0.3,0.3])

% 绘制结果
subplot(222)
surf(X_expanded_2, Y_expanded_2, Z_full_2, 'EdgeColor', 'none'); % 去除边缘线以便于观察
hcb = colorbar; % 添加色条
set(get(hcb,'Title') ,'String','MTF Value');
xlabel('f_x / µm ^{-1}');
ylabel('f_y / µm ^{-1}');
title('ML3');
view(2); % 设置为俯视图
xlim([-0.3,0.3]);ylim([-0.3,0.3])

subplot(223)
for i=1:size(a0,2)
    % 使用第i种颜色，确保点线使用相同颜色
    color = colorList(i, :); 
    hold on
    % plot(f1,a1(:,i),'-','Color', color, 'LineWidth',1)
    plot(f0,a0(:,i),'.-', 'Color', color)
end
legend(labels,'Interpreter','none','Location','best','NumColumns',2)
grid on
grid minor
xlabel('Spatial Freq. / µm ^{-1}')
ylabel('MTF Value')
subplot(224)
for i=1:size(a0,2)
    % 使用第i种颜色，确保点线使用相同颜色
    color = colorList(i, :); 
    hold on
    % plot(f1,a1(:,i),'-','Color', color, 'LineWidth',1)
    plot(f0,a0(:,i),'.-', 'Color', color)
end
legend(labels,'Interpreter','none','Location','best','NumColumns',2)
grid on
grid minor
xlabel('Spatial Freq. / µm ^{-1}')
ylabel('MTF Value')